<?php

// The data of templates/dto.tpl as the generator gives it to Div (lib/generator.php, template_data),
// printed as JSON for divide's Run > Refresh template data. The model is the first argument.

declare(strict_types=1);

require_once dirname(__DIR__) . '/lib/generator.php';

$file = $argv[1] ?? 'model/package_info.json';
$model = json_decode(generator\read($file), true, 64, JSON_THROW_ON_ERROR);
echo json_encode(generator\template_data(['model' => $file, 'dto' => is_array($model) ? $model : []]),
    JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES);
