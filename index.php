<?php
header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');
readfile(__DIR__ . DIRECTORY_SEPARATOR . 'index.html');
