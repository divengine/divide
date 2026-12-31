# Ejecutar Flows

divide ejecuta, pausa y reanuda los Flows de [Divengine PHP Runner](https://github.com/divengine/runner), el motor del Sequential Flow Model (SFM): un Flow de Blocks, cada uno con sus Steps, que hacen `call` y `jump` a otros Blocks y `pause`. **Los ejecuta Runner, no divide**: divide inicia la línea de comandos de Runner de la instalación de Composer de tu proyecto y muestra lo que dice. Runner analiza el YAML, ejecuta los Steps, sigue los calls y guarda el contexto.

Esta página es la **ejecución real**: las Functions del Flow se ejecutan, con todo lo que hagan (archivos, bases de datos, la red), y el diálogo Ejecutar Flow lo dice. Para ver lo que haría un Flow sin ejecutarlas, **simúlalo** con dobles de prueba (Shift+F9) y reprodúcelo paso a paso: ver [[Simulación de Flows|Flow Simulation]].

![Ctrl+F9 en un Flow: pausado dentro de dos calls, el registro de Runner y el contexto en la ventana Salida](images/run-flow.png)

## Lo que necesitas

- **PHP 8.1** o posterior en el `PATH`.
- Para [generar dos veces](#generar-dos-veces-y-comparar): **bubblewrap** en Linux (opcional).
- **Runner 0.2.0** o posterior instalado en el proyecto con Composer:

  ```bash
  composer require divengine/runner
  ```

  divide ejecuta `php vendor/divengine/runner/bin/run.php` (la carpeta de `config.vendor-dir` cuando composer.json la cambia). Sin él, Ctrl+F9 en un Flow dice cómo instalarlo.

El directorio `examples/runner` del repositorio es un proyecto listo para probar: `composer install` en él, ábrelo en divide y pulsa Ctrl+F9 en `flows/order.yml`.

## Ejecutar un Flow

Un Flow es un archivo YAML (`.yml`, `.yaml`) cuya raíz tiene `blocks`. En uno, **Ctrl+F9** (Ejecutar > Ejecutar) abre **Ejecutar Flow**; en un script PHP la misma tecla sigue ejecutando el script, y en una plantilla la renderiza. **Ejecutar > Argumentos...** abre el mismo diálogo. Un Flow modificado se guarda antes.

![El diálogo Ejecutar Flow antes de la primera ejecución: el contexto se guarda en .div/runner/, todavía no hay nada guardado y Reanudar está desactivado](images/run-flow-new.png)

- **Contexto inicial**: el contexto con el que empieza el Flow (el `--context` de Runner): un archivo JSON, o un objeto JSON escrito en el campo (`{"name": "Ana"}`). Vacío: un contexto vacío. Tiene que ser un objeto JSON; divide lo comprueba antes de ejecutar.
- **Raíz de funciones**: la carpeta de los archivos de actividades y condiciones (el `--root` de Runner). Vacío: el `_root_folder` del contexto, si no el `.div/runner.json` del proyecto (la etiqueta lo dice entonces), si no la carpeta del proyecto. Los módulos son carpetas dentro (`<raíz>/billing/total.php` para `module: billing`), o los `_modules` del contexto o de `.div/runner.json`. Ver [[Functions del Flow|Flow Functions]], que también los crea.
- **Guardar el contexto en**: el archivo donde Runner escribe el contexto resultante (`--save-context`), por defecto un archivo por Flow en la carpeta `.div/runner/` del proyecto (`flows/order.yml` se guarda en `.div/runner/flows/order.yml.context.json`). divide crea esa carpeta, con un `.gitignore` que deja los checkpoints fuera de Git. Cualquier otro archivo lo eliges tú. Vacío: no se guarda nada, y una ejecución pausada no podrá reanudarse. Con Runner 0.3.0 o posterior, una ejecución guardada en `.div/runner/` deja también su traza junto al checkpoint: ver [La traza de la ejecución](#la-traza-de-la-ejecuci%C3%B3n).
- **Carpeta de salida que comparar antes y después**: la carpeta donde el Flow escribe sus archivos (`build`, por ejemplo). divide la mira antes y después de la ejecución y dice qué cambió en ella: ver [Qué cambió en la carpeta de salida](#qué-cambió-en-la-carpeta-de-salida). Vacío: la del proyecto, de `.div/outputs.json` (la etiqueta dice cuál), y si no hay, ninguna.
- **Salida aprobada con la que compararla**: una carpeta con la salida que has aprobado (`tests/approved`, por ejemplo). Tras la ejecución, divide compara con ella la carpeta de salida: ver [La salida frente a una aprobada](#la-salida-frente-a-una-aprobada). Necesita una carpeta de salida. Vacío: la del proyecto, `approved` en `.div/outputs.json`, y si no hay, ninguna.
- Debajo, lo que guarda ahora ese archivo: nada todavía, una ejecución pausada (dónde se detuvo) o el final de la última ejecución.
- **Ejecutar** inicia el Flow. **Reanudar** continúa la ejecución pausada guardada en el archivo; es el botón por defecto (Intro) cuando hay una. **Examinar...** elige un archivo o carpeta para el campo en el que estabas.

Los cinco campos se recuerdan para cada Flow. Las rutas relativas son del proyecto: Runner se ejecuta en la carpeta del proyecto, así que el `_root_folder` y los `_modules` de un contexto también se toman desde ahí.

## Mientras se ejecuta

Un cuadro de progreso dice el Flow, el contexto, dónde se guarda, dónde va su traza (cuando la hay) y cuánto ha impreso el Flow. **Esc** lo detiene: PHP se termina.

Cuando acaba, el cuadro da el veredicto:

| Veredicto | Significa |
|---|---|
| **Hecho** | El Flow terminó (código de salida 0 de Runner). |
| **Pausado** | Un Step lo pausó (código de salida 3). No es un fallo: Reanudar lo continúa. |
| **Error** | Un Step o el Flow fallaron (código de salida 1): el error está en el informe y en Mensajes. |
| **No se ejecutó** | Runner rechazó la invocación (código de salida 2): un archivo que falta, un contexto que no es un objeto JSON, una opción no válida. El Flow no se ejecutó. |
| **Contexto no guardado** | El Flow se ejecutó, pero su contexto no pudo guardarse ni codificarse en JSON (un objeto o un closure dentro). El archivo guardado sigue como estaba. |
| **PHP terminó** | PHP murió antes de que Runner pudiera responder (`exit()`, un error fatal). No se guardó nada. |
| **Detenido** | Lo detuviste tú. No se guardó nada. |

## Lo que obtienes

La **ventana Salida** muestra el informe:

- **Estado**: `done`, `pausado en approval.ask (dentro de 2 call(s))`, `error`... y, para una ejecución reanudada, `reanudado, done`.
- **Resultado** y, tras un error, **Error**: el `_runner_result` y el `_runner_error` de Runner.
- Dónde se guardó el contexto, o por qué no se guardó, y dónde está la traza de la ejecución.
- **── carpeta de salida build ──**: con una carpeta de salida, los archivos que la ejecución añadió (`+`), cambió (`M`) y borró (`-`) en ella, y cuántos quedaron igual.
- **── salida aprobada tests/approved ──**: con una carpeta aprobada, si la salida es la aprobada, o los archivos sin aprobar aún (`+`), los distintos (`M`) y los ausentes (`-`).
- **── registro ──**: el registro de Runner de la ejecución (cada Step, call, retorno y pausa).
- **── contexto ──**: el contexto resultante, en JSON (con `_flow_state` y `_flow_stack` cuando está pausado).
- **── stderr ──**: lo que imprimió el Flow y los diagnósticos de Runner. La línea de comandos de Runner los mantiene separados del contexto.

Una ejecución deja el foco en la ventana Salida. **Ctrl+F9** ahí vuelve a ejecutar el mismo Flow: se abre Ejecutar Flow con lo que usó la última ejecución, y con **Reanudar** si quedó pausada. Si la ventana del Flow estaba cerrada, se vuelve a abrir. En la Salida de un render o de un script, Ctrl+F9 hace lo mismo que antes.

La **ventana Mensajes** lista los diagnósticos de Runner (`runner: ...`) y los avisos y errores de PHP, con su lugar cuando PHP lo da.

![Un Flow ejecutado sin su raíz de funciones: el error en Salida, el diagnóstico de Runner en Mensajes](images/run-flow-error.png)

## Pausar y reanudar

La posición de una ejecución pausada está en el contexto guardado: `_flow_state` (el Block y el Step donde se detuvo) y `_flow_stack` (los marcos de retorno de los calls dentro de los que estaba). **Reanudar** ejecuta de nuevo el Flow, en un proceso PHP nuevo, con ese archivo como contexto y el mismo archivo para guardar, como hace la reanudación del propio Runner:

```bash
php vendor/divengine/runner/bin/run.php flows/order.yml --context .div/runner/flows/order.yml.context.json --save-context .div/runner/flows/order.yml.context.json
```

La ejecución continúa después del Step que pausó y vuelve por cada call pendiente; los Steps que ya se ejecutaron no se repiten. El campo Contexto inicial no se usa al reanudar.

![El diálogo Ejecutar Flow con una ejecución pausada guardada: Intro la reanuda](images/run-flow-dialog.png)

divide protege una ejecución pausada:

- **Reanudar necesita una ejecución pausada.** Cuando el archivo falta, guarda una ejecución terminada o no es un contexto de Runner, Reanudar está desactivado y dice por qué. divide nunca empieza el Flow de nuevo en su lugar.
- **Empezar de nuevo pregunta.** **Ejecutar** cuando el archivo guarda una ejecución pausada pregunta antes, y también sobre un archivo que elegiste tú (fuera de `.div/runner/`) y que ya existe. Una ejecución terminada o fallida en el checkpoint propio de divide se reemplaza sin preguntar. En cualquier caso, el archivo solo se reemplaza cuando termina la nueva ejecución.
- **Una ejecución detenida no cambia nada.** Runner escribe el contexto solo cuando la ejecución termina, reemplazando el archivo de una vez; una ejecución que detienes con Esc deja el contexto guardado como estaba, así que la ejecución pausada todavía puede reanudarse.
- **Un contexto que no puede guardarse se dice**, y el archivo conserva el último bueno.

### La traza de la ejecución

Runner solo guarda el contexto con el que una ejecución termina o se pausa. Para ver el contexto antes de cualquier otro Step, divide pide a Runner (0.3.0 o posterior) la traza de la ejecución (`--trace`) cuando el checkpoint es el propio de divide, en `.div/runner/`: junto a `order.yml.context.json` queda `order.yml.trace.json`, y cada reanudación añade la siguiente (`order.yml.trace-2.json`, `order.yml.trace-3.json`...). Una ejecución nueva las reemplaza: escribe la primera traza y borra las de las reanudaciones. Un checkpoint que elegiste en otro sitio no tiene traza, y una ejecución que detienes no deja ninguna.

La traza es el registro de Runner de la ejecución: los Steps en orden, las Functions que llamaron y cómo cambió cada una el contexto. Runner recorta sus valores y oculta los secretos (contraseñas, tokens y similares), así que no es una copia del contexto. Queda fuera de Git con los checkpoints. **Probar Function** de [[Functions de Flows|Flow Functions]] toma de ella el contexto antes de un Step.

## Qué cambió en la carpeta de salida

Un generador suele escribir en una carpeta que queda fuera de Git (`build/` en `.gitignore`), así que Git no puede decir qué cambió una ejecución ahí. divide sí: indica la carpeta en **Carpeta de salida** de Ejecutar Flow, o una vez para todo el proyecto en `.div/outputs.json`:

```json
{"folder": "build"}
```

divide mira la carpeta justo antes de la ejecución y otra vez al terminar (también tras un error o si la detienes). El informe lista lo que difiere:

```
── carpeta de salida build ──
1 nuevos, 1 cambiados, 1 borrados, 1 sin cambios (antes y después de la ejecución; no dice qué programa los escribió)
M build/page.txt
- build/old.txt
+ build/sub/new.txt
Ejecutar > Cambios en la salida (Shift+F5) muestra cómo cambiaron.
```

**Ejecutar > Cambios en la salida** (**Shift+F5**) muestra cómo, en la ventana de diff del visor de [[Git]]: cada archivo bajo su barra, las líneas quitadas en rojo y las añadidas en verde, lado a lado con **S**. **Enter** abre el archivo en esa línea. No hace falta Git. La ventana muestra los cambios de la última ejecución, y la siguiente los sustituye.

Lo que divide hace aquí, y lo que no:

- **Solo mira.** divide no escribe, revierte ni borra nada en la carpeta; las dos miradas se guardan en memoria durante la sesión.
- **Dice qué difiere, no quién lo escribió.** Si otro programa escribe en la carpeta durante la ejecución, también aparece.
- **La carpeta es del proyecto**: dentro de él (también siguiendo enlaces), no el proyecto entero y no `.div`. No hace falta que exista antes de la primera ejecución.
- **Con límites**: se miran hasta 5.000 archivos (el informe avisa si había más). Un archivo se muestra línea a línea hasta 1 MiB (32 MiB en total); los más grandes y los binarios se comparan por el hash de su contenido y se muestran sin líneas. Los enlaces simbólicos no se siguen: un enlace se compara por adónde apunta.

## La salida frente a una aprobada

Al refactorizar una plantilla quieres saber que lo que escribe el generador sigue igual; al cambiarla a propósito, quieres decir que la salida nueva es la buena. Indica una carpeta con la salida que aprobaste en **Salida aprobada** de Ejecutar Flow, o una vez para todo el proyecto en `.div/outputs.json`:

```json
{"folder": "build", "approved": "tests/approved"}
```

Tras la ejecución, divide compara la carpeta de salida con la aprobada, igual que compara la carpeta de salida antes y después. El informe lo dice:

```
── salida aprobada tests/approved ──
1 sin aprobar aún, 1 distintos, 1 ausentes, 0 como los aprobados
M build/page.txt
- build/old.txt
+ build/sub/new.txt
Ejecutar > Diferencias con la aprobada muestra cómo; Ejecutar > Aceptar la salida como aprobada la convierte en la aprobada.
```

o, cuando coinciden, `La salida es la salida aprobada (2 archivo(s)).`

- **Ejecutar > Diferencias con la aprobada** muestra en qué difiere la salida, de la carpeta aprobada a la salida, en la misma ventana de diff que Cambios en la salida (una ventana aparte). **Enter** abre el archivo de la salida.
- **Ejecutar > Aceptar la salida como aprobada...** convierte la carpeta aprobada en lo que escribió la última ejecución. Pregunta antes, con cuántos archivos se escribirán y borrarán allí, y con No no hace nada. Es la única vez que divide escribe en la carpeta aprobada. Una primera aprobación crea la carpeta.

Aceptar es cuidadoso:

- **Antes vuelve a mirar las dos carpetas.** Si alguna cambió desde la comparación, no escribe nada: ejecuta el Flow otra vez y luego acepta.
- **No se acepta nada** cuando un archivo que aceptar es un enlace simbólico o no se pudo leer, cuando se llegó al límite de archivos, o cuando una ruta de la carpeta aprobada pasa por un enlace.
- **Cada archivo se escribe entero** (un archivo temporal que luego lo sustituye), tras comprobar que su contenido es el que se comparó. Primero se borran los archivos que faltan en la salida, y se quitan las carpetas que quedan vacías.
- **La carpeta aprobada es del proyecto**: dentro de él, no todo el proyecto ni `.div`, y ni dentro de la carpeta de salida ni conteniéndola.

La carpeta aprobada dice si la salida es la que aprobaste, no si el Flow escribe lo mismo cada vez: para eso, [genera dos veces](#generar-dos-veces-y-comparar).

## Generar dos veces y comparar

Un Flow puede escribir otra salida en cada ejecución: una fecha, un orden aleatorio, un `uniqid()`. [[Verificación de plantillas|Checking Templates]] avisa de algunos casos; **Ejecutar > Generar dos veces y comparar...** lo muestra. Abre el mismo diálogo, con el título **Generar dos veces**, ejecuta el Flow dos veces en un sandbox y compara lo que escribió cada ejecución.

- Necesita una **carpeta de salida** que exista (ejecuta antes el Flow una vez). **Reanudar** queda desactivado: las dos ejecuciones empiezan de cero.
- **Solo en Linux, con bubblewrap** (`bwrap`, el paquete `bubblewrap` de la distribución). Sin él, divide dice por qué y no ejecuta nada.

En el sandbox:

- **El proyecto es de solo lectura**, igual que el resto del sistema.
- **La carpeta de salida de cada ejecución es una carpeta temporal vacía**, montada en su lugar. La carpeta de salida del proyecto no se toca, y las dos temporales se borran tras la comparación.
- **`/tmp` es privado** y está vacío, y **no hay red**.
- **No se guarda nada**: ni contexto ni checkpoint.

Un Flow que escribe en otro sitio, o necesita una base de datos, un servidor de correo o una API, falla ahí. El informe lo dice y muestra lo que dijo cada ejecución.

El informe en la ventana Salida:

```
Estado: generado dos veces (done / done)
Sandbox: bubblewrap: el proyecto de solo lectura, la carpeta de salida en una temporal, un /tmp privado, sin red
Cada ejecución empezó con la carpeta de salida vacía, y no se guardó nada.

── generado dos veces: carpeta de salida build ──
0 solo en la segunda ejecución, 1 distintos, 0 solo en la primera, 1 iguales
M build/stamp.txt
La ventana Generado dos veces muestra cómo, de la primera ejecución a la segunda.
No se tocó build del proyecto: las dos salidas estaban en carpetas temporales, ya borradas.
```

Cuando difieren, la ventana **Generado dos veces** muestra cómo, en la misma ventana de diff que Cambios en la salida. Cuando coinciden, el informe dice `Las dos ejecuciones escribieron la misma salida (1 archivo(s)).` y que **la misma salida dos veces no prueba que sea correcta**: para eso, compárala con una [salida aprobada](#la-salida-frente-a-una-aprobada).

Ninguna ejecución se fija: ni reloj fijo ni semilla aleatoria fija, porque ocultaría justo lo que se busca. Como cada ejecución empieza con la carpeta vacía, un generador que lee su propia salida anterior puede dar otra cosa que una ejecución normal.

## Límites

- Los Flows son código PHP de confianza: las actividades y condiciones se ejecutan con tus permisos. Runner no es una caja de arena, y divide tampoco.
- divide ejecuta un Flow de principio a fin o hasta su pausa: no avanza Block a Block ni Step a Step. Sus Blocks y Steps se muestran y se editan en la [[ventana Flow|Flow Structure]] (Ctrl+T), como un árbol, no como un diagrama.
- Solo Flows en YAML: un Flow escrito en PHP es un script PHP, y Ctrl+F9 lo ejecuta como tal.
- Una ejecución a la vez, sin planificador, cola ni historial de trabajos: el informe de una ejecución queda en la ventana Salida hasta la siguiente.
- El contexto pasa por JSON, como lo guarda la línea de comandos de Runner: un objeto vacío `{}` vuelve como `[]`.
