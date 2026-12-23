<?php
/**
 * CodeIgniter 3 Entry Point for Project Atlas
 */
define('ENVIRONMENT', isset($_SERVER['CI_ENV']) ? $_SERVER['CI_ENV'] : 'development');

$system_path = 'system';
$application_folder = 'application';
$view_folder = '';

if (defined('STDIN')) {
    chdir(dirname(__FILE__));
}

if (($_temp = realpath($system_path)) !== FALSE) {
    $system_path = $_temp.DIRECTORY_SEPARATOR;
} else {
    $system_path = strtr(rtrim($system_path, '/\\'), '/\\', DIRECTORY_SEPARATOR.DIRECTORY_SEPARATOR).DIRECTORY_SEPARATOR;
}

define('SELF', pathinfo(__FILE__, PATHINFO_BASENAME));
define('BASEPATH', $system_path);
define('FCPATH', dirname(__FILE__).DIRECTORY_SEPARATOR);
define('SYSDIR', basename(BASEPATH));
define('APPPATH', $application_folder.DIRECTORY_SEPARATOR);

// Same-origin demo proxy. Forward only the four portal operations, never a management key.
$path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH);
$routes = ['/chat'=>'POST', '/feedback'=>'POST', '/source'=>'GET', '/forecasts'=>'GET'];
if (isset($routes[$path])) {
    if ($_SERVER['REQUEST_METHOD'] !== $routes[$path]) {
        http_response_code(405);
        exit;
    }
    $base = rtrim(getenv('ATLAS_API_URL') ?: 'http://127.0.0.1:8000', '/');
    $url = $base . $path;
    if ($routes[$path] === 'GET') $url .= '?' . http_build_query($_GET);
    $ch = curl_init($url);
    curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER=>true, CURLOPT_TIMEOUT=>100]);
    if ($routes[$path] === 'POST') {
        curl_setopt($ch, CURLOPT_POST, true);
        curl_setopt($ch, CURLOPT_POSTFIELDS, file_get_contents('php://input'));
        curl_setopt($ch, CURLOPT_HTTPHEADER, ['Content-Type: application/json']);
    }
    $body = curl_exec($ch);
    $status = curl_getinfo($ch, CURLINFO_HTTP_CODE) ?: 502;
    http_response_code($status);
    header('Cache-Control: private, no-store');
    header('Content-Type: ' . ($path === '/source' && $status === 200 ? 'application/pdf' : 'application/json'));
    echo $body;
    exit;
}

if (!file_exists(BASEPATH . 'core/CodeIgniter.php')) {
    // Standalone fallback router if full system folder is not mounted
    require_once APPPATH . 'libraries/Atlas_client.php';
    
    // Simple direct routing for standalone PHP development
    $uri = $_SERVER['REQUEST_URI'] ?? '/';
    if (strpos($uri, 'chat/send') !== false) {
        $client_id = $_POST['client_id'] ?? 'C-01';
        $message   = $_POST['message'] ?? '';
        $atlas = new Atlas_client();
        $res = $atlas->send_chat($client_id, $message);
        $res['answer_escaped'] = nl2br(htmlspecialchars($res['answer'], ENT_QUOTES, 'UTF-8'));
        header('Content-Type: application/json');
        echo json_encode($res);
        exit;
    }
    
    require APPPATH . 'views/chat_view.php';
    exit;
}

require_once BASEPATH.'core/CodeIgniter.php';
