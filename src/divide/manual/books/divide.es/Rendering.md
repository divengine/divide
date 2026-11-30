# Renderizado

**Ctrl+F9** (Ejecutar > Ejecutar) en una plantilla la renderiza a través de PHP y del motor Div real, y muestra el resultado junto al código. (En un script PHP la misma tecla ejecuta el script: ver [[Ejecutar PHP|Running PHP]].)

![plantilla y salida lado a lado](images/hero.png)

![un render con el Div real, y la salida siguiendo cada guardado](images/rendering.gif)

## El recuadro de progreso

Mientras Div trabaja, un recuadro como el *Compiling* de Turbo Pascal muestra la plantilla, el archivo de datos, el motor y un reloj; las plantillas grandes pueden tardar un rato, y **Esc** detiene el render.

Debajo corre una barra al estilo de Norton Commander, dibujada con los bloques del propio juego de caracteres del PC: `█` y `▓` llenan una pista de `░`. Div no dice cuánto le falta, así que un bloque va y viene por la pista mientras trabaja; cuando termina, la barra se llena, sea cual sea el veredicto; solo una detención (**Esc**) deja la pista como estaba. El mismo recuadro, y la misma barra, aparecen al ejecutar PHP (ver [[Ejecutar PHP|Running PHP]]), al verificar (**Alt+F9**) y en la [[Traza del render|Render Trace]].

![el recuadro de progreso mientras Div trabaja](images/progress-running.png) Cuando termina, el recuadro da el veredicto, **Correcto**, **Avisos** o **Errores**, con la versión de Div, el tamaño de la salida y el número de mensajes. La salida ya está detrás; cualquier tecla cierra el recuadro. También se cierra solo: a los dos segundos si todo fue bien, a los cinco cuando hay avisos o errores, para que te dé tiempo a leerlos (también están en la ventana Mensajes).

![el recuadro de progreso tras un render](images/render-box.png)

## Qué se renderiza

- **La plantilla**: la activa; o, desde un archivo de datos, la plantilla a la que pertenece; o la última renderizada. Sus **cambios sin guardar se incluyen**, y a Div se le da su ruta real para que funcionen los includes relativos. Las plantillas sin título no se renderizan: ver *Save first* en [[Verificación de plantillas|Checking Templates]].
- **Los datos**: por convención de Div, `page.tpl` toma `page.json`, a su lado. **Ejecutar > Archivo de datos…** elige otro archivo, y divide recuerda la elección en `.div/data-files.json` del proyecto (dos rutas relativas al proyecto), así que se mantiene al volver a abrirlo; el botón **Convención** del diálogo la olvida y vuelve a la convención. Una plantilla o un archivo de datos fuera del proyecto se elige solo para la sesión. Sus datos también pueden venir de un script del proyecto: ver *Datos de un proveedor* más abajo. **Ejecutar > Editar datos** abre el archivo de datos (creándolo si hace falta). Si el archivo de datos está abierto, se usa el buffer del editor.
- **El directorio de trabajo** es la carpeta del proyecto, como en las verificaciones de includes.

El primer render coloca la plantilla a la izquierda y la Salida a la derecha. La ventana Salida es de solo lectura y está resaltada, así que las etiquetas de Div que quedaron sin procesar destacan. Su línea de estado dice qué se renderizó: `index.tpl + index.json · Div 6.1.2 · 0.08s`.

## Datos de un proveedor

Algunas plantillas no se renderizan con un archivo de datos tal cual: el generador construye antes sus datos en código (añade claves, rellena valores por defecto). Un **proveedor** es un script PHP de tu proyecto que imprime esos datos como JSON, así que la plantilla se renderiza con lo que el generador le da de verdad. Se indica en `.div/data-files.json` del proyecto, en lugar del archivo de datos:

```json
{"templates": {"templates/dto.tpl": {"provider": {"php": "tools/template-data.php", "args": ["model/package_info.json"], "timeout_seconds": 10}}}}
```

- `php` es un script del proyecto (una ruta relativa a él; uno que lleva fuera del proyecto no se ejecuta). `args` y `timeout_seconds` (de 1 a 60, 10 por defecto) son opcionales.
- divide ejecuta `php SCRIPT ARGS` con el PHP que usa, en la carpeta del proyecto, sin nada en su entrada y con `DIVIDE_TEMPLATE` (la plantilla, relativa al proyecto) y `DIVIDE_DATA_PROVIDER=1` en su entorno. Debe terminar con 0 e imprimir un objeto JSON, JSON estricto (`NaN` e `Infinity` se rechazan). Lo que escribe en la salida de errores se muestra en el diagnóstico pero no se guarda en disco. Los errores de PHP van a la salida de errores, nunca a los datos.
- Una entrada de proveedor que no es válida (un script fuera del proyecto, una clave desconocida, un límite de tiempo fuera de rango) se informa, y su plantilla no tiene datos: no se renderiza con la convención de Div en su lugar.
- `examples/generator` tiene uno: `tools/template-data.php`.

**Solo se ejecuta cuando lo pides.** **Ejecutar > Actualizar datos de la plantilla** ejecuta una vez el proveedor de la plantilla activa, con un recuadro de progreso (**Esc** lo detiene y termina PHP). Nada más lo ejecuta: ni abrir el proyecto o la plantilla, ni escribir, ni el completado, ni Ejecutar > Verificar, ni la traza del render, ni el servidor MCP.

- **Confianza.** La primera actualización pregunta si confías en el script, nombrándolo con sus argumentos, la carpeta y los límites. Es PHP real con efectos reales en tu ordenador: no es un sandbox. **Cancelar** es la opción inicial. La respuesta se guarda en tu propia configuración, nunca en el proyecto, para ese proyecto y ese script con esos argumentos; otro script u otros argumentos vuelven a preguntar. Confiar en Ejecutar, un Flow o una Mock Simulation no da confianza a un proveedor.
- **El snapshot.** Lo que imprimió el proveedor se guarda como snapshot de la plantilla en `.div/data-snapshots/` (un `.gitignore` allí lo deja fuera de git). Ctrl+F9, la traza del render (F7) y el completado lo usan como datos de la plantilla. Un snapshot hecho por otro script u otros argumentos no se usa nunca.
- **Sin snapshot, sin datos.** Una plantilla cuyo proveedor no tiene un snapshot válido no se renderiza con la convención de Div ni con otro archivo: divide lo dice y ofrece **Actualizar ahora**.
- **El script que se ejecuta es el que viste.** divide vuelve a leer el script justo antes de iniciar PHP: si cambió desde que se mostró la pregunta o los cambios, no se ejecuta nada. Si cambia mientras PHP se ejecuta, la salida no se guarda. Los archivos que el script incluye o lee no se comprueban: un proveedor es código de confianza de tu propio proyecto.
- **Cuando el script cambia**, el snapshot queda *desactualizado*: se sigue usando, con un aviso, y la siguiente actualización muestra primero qué cambió en el script.
- **Cuando una actualización falla** (un código de salida distinto de 0, una salida que no es un objeto JSON, el límite de tiempo, más de 5 MB de salida, Esc, PHP que no se puede iniciar, un snapshot que no se puede guardar), **Messages** dice por qué, con los errores de PHP en su sitio, y **Salida** muestra su salida de errores. Se conservan los últimos datos válidos.
- **Ejecutar > Proveedor de datos de la plantilla** muestra el proveedor, si es de confianza y el estado de su snapshot, y permite **Retirar confianza** o **Borrar snapshot**.
- **Ejecutar > Editar datos** abre el script del proveedor. **Ejecutar > Archivo de datos** sustituye el proveedor por un archivo de datos, y su botón **Convención**, por la convención de Div.

## Renderizar de nuevo

Mientras la ventana Salida está abierta, **guardar la plantilla o sus datos vuelve a renderizar** en segundo plano, sin mover el foco y sin el recuadro (un indicador gira en la línea de estado). **Alt+F5** trae de vuelta la ventana Salida; si no hay ninguna, renderiza.

## Mensajes

Los avisos propios de Div, los notices de PHP y los problemas con los datos van a la [[ventana Mensajes|Checking Templates]], debajo de las verificaciones de la plantilla. Por ejemplo `DATA: Div could not decode the data as an object; rendering without data` cuando el JSON está roto; los datos se decodifican con el propio `jsonDecode()` de Div, así que lo que ves es lo que recibe la plantilla.

Un comportamiento de Div que conviene conocer: un archivo de datos se decodifica antes de que exista ninguna variable, así que las `$references` dentro de `page.json` salen vacías. divide añade una nota cuando ocurre. Las referencias sí funcionan en el JSON dentro de las plantillas, p. ej. `{= card: {"who": $person.name} =}`.

## Elegir el motor

Ver [[Instalación|Installation]]: `DIVIDE_DIV_PHP`, la [[configuración de Div|Div Setup]] del proyecto, **Opciones > Motor Div…**, o el `vendor/` del proyecto. Cuando no se encuentra Div, Ctrl+F9 te dice cómo instalarlo.

Div renderiza con la [[configuración de Div|Div Setup]] del proyecto (`.div/setup.json`): sus carpetas de plantillas, extensiones, dialecto, globales, funciones y petición simulada, como los configuraría tu aplicación.

## Cómo llegó Div ahí

**Depurar > Traza del render** renderiza de la misma forma y te deja reproducir cada cambio que Div hizo en la plantilla, paso a paso, hasta el punto fijo en el que ya no cambia nada. Ver [[Traza del render|Render Trace]].
