<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');
header('Access-Control-Allow-Origin: *');

if (isset($_GET['action']) && $_GET['action'] === 'settings') {
    $ctx = stream_context_create(['http' => ['method' => 'GET', 'timeout' => 2.0, 'ignore_errors' => true]]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/settings', false, $ctx);
    echo $raw !== false ? $raw : '{}';
    exit;
}

if (isset($_GET['action']) && $_GET['action'] === 'icon') {
    $id = isset($_GET['id']) ? rawurlencode($_GET['id']) : '';
    $ctx = stream_context_create(['http' => ['method' => 'GET', 'timeout' => 4.0, 'follow_location' => 1, 'ignore_errors' => true]]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/icon?id=' . $id, false, $ctx);
    if ($raw !== false && strlen($raw) > 20) {
        header('Content-Type: image/png');
        header('Cache-Control: public, max-age=86400');
        echo $raw;
        exit;
    }
    http_response_code(404);
    exit;
}

if (isset($_GET['action']) && $_GET['action'] === 'launch') {
    $id = isset($_GET['id']) ? $_GET['id'] : '';
    $body = json_encode(['id' => $id]);
    $ctx = stream_context_create([
        'http' => [
            'method' => 'POST',
            'header' => "Content-Type: application/json\r\nContent-Length: " . strlen($body) . "\r\n",
            'content' => $body,
            'timeout' => 3.0,
            'ignore_errors' => true,
        ],
    ]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/launch', false, $ctx);
    echo $raw !== false ? $raw : json_encode(['ok' => false]);
    exit;
}

if (isset($_GET['action']) && $_GET['action'] === 'power') {
    $plan = isset($_GET['plan']) ? $_GET['plan'] : 'balanced';
    $body = json_encode(['plan' => $plan]);
    $ctx = stream_context_create([
        'http' => [
            'method' => 'POST',
            'header' => "Content-Type: application/json\r\nContent-Length: " . strlen($body) . "\r\n",
            'content' => $body,
            'timeout' => 2.5,
            'ignore_errors' => true,
        ],
    ]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/power', false, $ctx);
    echo $raw !== false ? $raw : json_encode(['ok' => false]);
    exit;
}

if (isset($_GET['action']) && $_GET['action'] === 'control') {
    $body = json_encode([
        'type' => isset($_GET['type']) ? $_GET['type'] : '',
        'value' => isset($_GET['value']) ? $_GET['value'] : '',
        'action' => isset($_GET['cmd']) ? $_GET['cmd'] : '',
    ]);
    $ctx = stream_context_create([
        'http' => [
            'method' => 'POST',
            'header' => "Content-Type: application/json\r\nContent-Length: " . strlen($body) . "\r\n",
            'content' => $body,
            'timeout' => 3.0,
            'ignore_errors' => true,
        ],
    ]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/control', false, $ctx);
    echo $raw !== false ? $raw : json_encode(['ok' => false]);
    exit;
}

if (isset($_GET['action']) && $_GET['action'] === 'fan') {
    $mode = isset($_GET['mode']) ? $_GET['mode'] : 'cycle';
    $body = json_encode(['mode' => $mode]);
    $ctx = stream_context_create([
        'http' => [
            'method' => 'POST',
            'header' => "Content-Type: application/json\r\nContent-Length: " . strlen($body) . "\r\n",
            'content' => $body,
            'timeout' => 2.0,
            'ignore_errors' => true,
        ],
    ]);
    $raw = @file_get_contents('http://127.0.0.1:8780/api/fan', false, $ctx);
    echo $raw !== false ? $raw : json_encode(['ok' => false]);
    exit;
}

$url = 'http://127.0.0.1:8780/api/metrics';
$ctx = stream_context_create([
    'http' => [
        'method' => 'GET',
        'timeout' => 4.0,
        'ignore_errors' => true,
    ],
]);

$raw = @file_get_contents($url, false, $ctx);
if ($raw === false) {
    http_response_code(503);
    echo json_encode([
        'error' => true,
        'collector_offline' => true,
        'message' => 'Telemetry server (server.py) belum berjalan di port 8780. Jalankan start_dashboard.bat di laptop.',
    ]);
    exit;
}

echo $raw;
