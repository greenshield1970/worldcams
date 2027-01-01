<?php
/**
 * WorldCams deploy receiver — worldcams.bochek.com
 *
 * Put this file in the site root (the worldcams.bochek.com folder) and put the
 * shared deploy token in a text file next to it, named:
 *   deploy-worldcams-token.txt
 * (also accepted: deploy-token.txt, token.txt, or the WORLDCAMS_DEPLOY_TOKEN
 *  environment variable if the host provides one).
 *
 * The GitHub Action POSTs a zip of dist/ with the header X-Deploy-Token.
 * This script writes the static files into its own folder (the site root),
 * skips .php and .md files, and NEVER deletes anything.
 */
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

const MAX_ZIP_BYTES = 134217728; // 128 MB
const MAX_FILES = 6000;
const TOKEN_FILES = ['deploy-worldcams-token.txt', 'deploy-token.txt', 'token.txt'];

function wc_out(int $code, array $body): void
{
    http_response_code($code);
    echo json_encode($body, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    wc_out(405, ['ok' => false, 'error' => 'POST only']);
}

// ---- 1. Token check -------------------------------------------------------
$token = '';
foreach (TOKEN_FILES as $tf) {
    $p = __DIR__ . DIRECTORY_SEPARATOR . $tf;
    if (is_readable($p)) {
        $token = trim((string) file_get_contents($p));
        if ($token !== '') {
            break;
        }
    }
}
if ($token === '') {
    $env = getenv('WORLDCAMS_DEPLOY_TOKEN');
    if (is_string($env) && trim($env) !== '') {
        $token = trim($env);
    }
}
if ($token === '') {
    wc_out(503, ['ok' => false, 'error' => 'Deploy token is not set on the host.']);
}
$given = $_SERVER['HTTP_X_DEPLOY_TOKEN'] ?? '';
if (!is_string($given) || trim($given) === '' || !hash_equals($token, trim($given))) {
    wc_out(403, ['ok' => false, 'error' => 'Bad or missing X-Deploy-Token.']);
}

// ---- 2. Zip body ----------------------------------------------------------
if (!class_exists('ZipArchive')) {
    wc_out(500, ['ok' => false, 'error' => 'PHP zip extension is not available on this host.']);
}
$declared = (int) ($_SERVER['CONTENT_LENGTH'] ?? 0);
if ($declared > MAX_ZIP_BYTES) {
    wc_out(413, ['ok' => false, 'error' => 'Zip is too large.']);
}
$raw = file_get_contents('php://input');
if ($raw === false || $raw === '') {
    wc_out(400, ['ok' => false, 'error' => 'Empty request body.']);
}
if (strlen($raw) > MAX_ZIP_BYTES) {
    wc_out(413, ['ok' => false, 'error' => 'Zip is too large.']);
}

$tmp = tempnam(sys_get_temp_dir(), 'wcdeploy_');
if ($tmp === false) {
    wc_out(500, ['ok' => false, 'error' => 'Cannot create a temporary file.']);
}
if (file_put_contents($tmp, $raw) === false) {
    @unlink($tmp);
    wc_out(500, ['ok' => false, 'error' => 'Cannot write the temporary file.']);
}
unset($raw);

$zip = new ZipArchive();
if ($zip->open($tmp) !== true) {
    @unlink($tmp);
    wc_out(400, ['ok' => false, 'error' => 'Body is not a valid zip file.']);
}

set_time_limit(300);

// A full checkout zip has a top-level dist/ folder. In that case only files
// under dist/ are deployed (written to the site root without the prefix).
$hasDist = false;
$total = $zip->numFiles;
for ($i = 0; $i < $total; $i++) {
    $n = $zip->getNameIndex($i);
    if (is_string($n) && str_starts_with(str_replace('\\', '/', $n), 'dist/')) {
        $hasDist = true;
        break;
    }
}

$hostScript = basename(__FILE__);
$written = 0;
$skipped = 0;
$errors = [];
$sampleFiles = [];

for ($i = 0; $i < $total; $i++) {
    $name = $zip->getNameIndex($i);
    if (!is_string($name) || $name === '') {
        continue;
    }
    $name = str_replace('\\', '/', $name);
    if (str_ends_with($name, '/')) {
        continue; // directory entry
    }
    if ($written >= MAX_FILES) {
        $errors[] = 'file limit reached';
        break;
    }

    $lower = strtolower($name);
    if (str_starts_with($lower, '__macosx/') || str_contains($lower, '/__macosx/')
        || str_starts_with($lower, '.git/') || str_contains($lower, '/.git/')) {
        $skipped++;
        continue;
    }
    if ($hasDist) {
        if (str_starts_with($lower, 'dist/')) {
            $name = substr($name, 5);
        } else {
            $skipped++;
            continue;
        }
    }
    $name = ltrim($name, '/');
    if ($name === '' || str_contains($name, '..') || str_contains($name, "\0")) {
        $skipped++;
        continue;
    }

    $lower = strtolower($name);
    $base = basename($name);
    // Skip scripts and docs. Never overwrite the deploy receiver or its token.
    if (str_ends_with($lower, '.php') || str_ends_with($lower, '.phtml')
        || str_ends_with($lower, '.phar') || str_ends_with($lower, '.md')) {
        $skipped++;
        continue;
    }
    if ($base === $hostScript || in_array($base, TOKEN_FILES, true)) {
        $skipped++;
        continue;
    }
    // Skip hidden files and folders, except Apache's .htaccess.
    if ($base !== '.htaccess' && str_starts_with($base, '.')) {
        $skipped++;
        continue;
    }
    if (preg_match('#(^|/)\.[^/]+/#', $name)) {
        $skipped++;
        continue;
    }

    $dest = __DIR__ . DIRECTORY_SEPARATOR . str_replace('/', DIRECTORY_SEPARATOR, $name);
    $dir = dirname($dest);
    if (!is_dir($dir) && !@mkdir($dir, 0755, true) && !is_dir($dir)) {
        $errors[] = 'mkdir failed: ' . $name;
        continue;
    }
    if (is_link($dest)) {
        $errors[] = 'skipped symlink: ' . $name;
        continue;
    }
    $data = $zip->getFromIndex($i);
    if ($data === false) {
        $errors[] = 'read failed: ' . $name;
        continue;
    }
    if (@file_put_contents($dest, $data) === false) {
        $errors[] = 'write failed: ' . $name;
        continue;
    }
    @chmod($dest, 0644);
    $written++;
    if (count($sampleFiles) < 25) {
        $sampleFiles[] = $name;
    }
}

$zip->close();
@unlink($tmp);

// Never deletes: files already on the host that are not in the zip stay as they are.
wc_out(200, [
    'ok' => true,
    'written' => $written,
    'skipped' => $skipped,
    'errors' => count($errors),
    'error_samples' => array_slice($errors, 0, 10),
    'sample_files' => $sampleFiles,
    'had_dist_folder' => $hasDist,
    'deployed_at' => gmdate('c'),
]);
