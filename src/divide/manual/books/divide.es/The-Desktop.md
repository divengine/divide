# El escritorio

divide es un escritorio Turbo Vision: una barra de menús arriba, ventanas superpuestas en el centro y una línea de estado abajo. Si usaste Turbo Pascal o Borland C++, tus dedos ya lo conocen.

![Ventana > Mosaico con el proyecto, una plantilla y un componente](images/window-tile.png)

![ventanas en mosaico, ampliadas y en cascada; los temas en todo el escritorio](images/desktop.gif)

## Una carpeta, un archivo o nada

divide trabaja con una carpeta a la vez, el proyecto, como hace un editor como VS Code. Lo que abre depende de cómo arranca:

| Comando | Abre |
|---|---|
| `divide ~/sitios/shop` | esa carpeta como proyecto, con la ventana de proyecto (`divide .`: la carpeta en la que estás) |
| `divide pagina.tpl` | el archivo por sí solo, sin carpeta |
| `divide ~/sitios/shop pagina.tpl` | la carpeta, y el archivo en ella |
| `divide` | nada: la ventana de bienvenida |

![la ventana de bienvenida: empezar, las carpetas y archivos abiertos hace poco](images/welcome.png)

La **ventana de bienvenida** empieza con un archivo nuevo, abrir un archivo (F3), abrir una carpeta y la ayuda. Debajo están las carpetas y archivos que abriste hace poco, los más recientes primero, cada uno con la carpeta donde está. **Enter** abre el que está bajo la barra, **Supr** lo quita de su lista, y al escribir se filtra, como en toda lista. Se va cuando algo se abre; **Ayuda > Bienvenida** la muestra de nuevo.

![el menú Archivo: abrir un archivo o una carpeta, cerrar la carpeta](images/file-menu.png)

- **Archivo > Abrir archivo...** (F3) abre un archivo, con carpeta o sin ella.
- **Archivo > Abrir carpeta...** convierte una carpeta en el proyecto. Las ventanas de la carpeta anterior se cierran, y antes divide pregunta por los cambios sin guardar. Sus servidores de lenguaje, depurador y servidor web se detienen.
- **Archivo > Cerrar carpeta** cierra todas las ventanas y vuelve a la ventana de bienvenida.

Sin carpeta, **Ctrl+B**, **Buscar en archivos** y la [[configuración de Div|Div Setup]] del proyecto ofrecen abrir una, e **Ir a archivo** lista los archivos abiertos. El render, los includes y git toman la carpeta del archivo que se edita.

## Menús

**F10** abre el primer menú, **Alt + la letra roja** abre un menú directamente (Alt+A Archivo, Alt+J Ejecutar, Alt+H Herramientas, Alt+V Ventana…). Dentro de un menú, las flechas mueven, la letra roja o **Enter** eligen y **Esc** cierra. El ratón también funciona.

![el menú Ejecutar](images/menu-run.png)

| Menú | Qué hay |
|---|---|
| **Archivo** | Nuevo, Abrir archivo (F3), Abrir carpeta, Cerrar carpeta, Guardar (F2), Guardar como, Guardar todo, Salir (Alt+X) |
| **Editar** | Deshacer, Rehacer, Cortar, Copiar, Pegar, Seleccionar todo, Completar (Ctrl+Space) |
| **Buscar** | Buscar, Reemplazar, Buscar de nuevo, Buscar en archivos (Shift+F2), Ir a línea, Ir a la plantilla incluida, Esquema (Ctrl+O: ver [[Esquema\|Outline]]), Ir a archivo (Ctrl+P), Paleta de comandos (Alt+P): ver [[Buscar archivos y comandos\|Finding Files and Commands]], Error anterior / Error siguiente |
| **Ejecutar** | Ejecutar (Ctrl+F9: renderizar una plantilla, ejecutar un script PHP o un [[Flow de Runner\|Running Flows]]), Pasar por encima (F8), Trazar dentro (F7), Salir de la función, Ir al cursor (F4), Reiniciar programa (Ctrl+F2), Argumentos, Ejecutar en terminal, Servidor web, Verificar (Alt+F9), Salida, Cambios en la salida (Shift+F5), Diferencias con la aprobada, Aceptar la salida como aprobada, Generar dos veces y comparar, Archivo de datos, Editar datos, Árbol de datos (Ctrl+T), Estructura del Flow (Ctrl+T en un Flow de Runner: [[Estructura del Flow\|Flow Structure]]) |
| **Depurar** | Evaluar (Ctrl+F4), Vigilancias, Pila de llamadas (Ctrl+F3), Añadir vigilancia (Ctrl+F7), Punto de ruptura (Ctrl+F8): ver [[Depurar PHP\|Debugging PHP]]; Traza del render: ver [[Traza del render\|Render Trace]] |
| **Git** | Cambios, Historial, Ramas, Commit, Pull, Push, Fetch, Diff del archivo, Historial del archivo, Autoría (blame), Pull requests e issues: ver [[Git]] |
| **Herramientas** | Dialector, Traducir una plantilla, [[Paquetes Composer\|Composer]] |
| **Ventana** | Proyecto (Ctrl+B), Mensajes, Mosaico, Cascada, Zoom, Siguiente, Anterior, Cerrar, Cerrar todas |
| **Opciones** | Colores (el tema y la profundidad de color), Idioma (de la interfaz), símbolos simples o marcas de tipo de archivo, servidores de lenguaje, motor Div, [[configuración de Div\|Div Setup]], Xdebug, [[servidor MCP\|MCP Server]] |
| **Ayuda** | Contenido, Libros, Índice (Shift+F1), Buscar tema (Ctrl+F1), Buscar (en los libros por palabras, por relevancia), Tema anterior (Alt+F1), Uso de la ayuda (F1), Bienvenida, Acerca de: ver [[Ayuda\|Help]] |

## Ventanas

Cada ventana tiene un número en su borde superior (**Alt+1…9** va a ella) y, en los editores, `* line:col` en el borde inferior, donde `*` indica cambios sin guardar.

- **F6** / **Shift+F6** (también Ctrl+PgDn / Ctrl+PgUp): ventana siguiente / anterior.
- **F5**: amplía la ventana a todo el escritorio y la devuelve a su tamaño.
- **Alt+F3** o **Ctrl+W**: la cierra (divide pregunta por los cambios sin guardar).
- Arrastra una ventana por su título, cambia su tamaño desde una esquina inferior, haz clic en `[■]` para cerrarla y en `[▲]` para ampliarla.
- **Ventana > Mosaico** coloca las ventanas en una cuadrícula junto a la ventana del proyecto, que conserva su lugar en el borde izquierdo; **Cascada** las apila.

Las barras de desplazamiento están en el borde de la ventana activa, como en Turbo Pascal: la vertical en el borde derecho (`▲ ▒ ■ ▼`), la horizontal en el borde inferior después del `line:col` (`◄ ▒ ■ ►`), así el texto conserva la columna y la fila que ocuparía una barra dentro de la ventana. Una flecha mueve una línea, un clic en la pista una página, y el `■` se puede arrastrar; el foco se queda en el texto. Las ventanas en segundo plano muestran un borde simple, y una barra solo aparece cuando hay algo que desplazar.

Tipos de ventanas: editores (plantillas, datos, PHP y los [[otros archivos|Other Files]] de un proyecto: HTML, CSS, JavaScript, Markdown, YAML, CSV…), la [[Ventana de proyecto|Project Window]], la Salida de un render o de un script, la ventana Mensajes, las ventanas Vigilancias y Pila de llamadas del [[depurador|Debugging PHP]], el registro del [[Servidor web|Web Server]], el árbol de datos, el [[Dialector|Dialector]] y la ventana de [[Ayuda|Help]].

## Línea de estado

El lado izquierdo muestra las teclas que importan. El lado derecho te informa sobre la ventana en la que estás:

- en una plantilla, `Div` (más el nombre del dialecto cuando no es el de por defecto), o el error o aviso bajo el cursor, o la cuenta de problemas;
- en un archivo de datos, `JSON correcto` o el error de JSON con su línea y columna;
- en cualquier otro archivo, su lenguaje (`Markdown`, `YAML`, `CSV`…);
- en la ventana Salida, qué plantilla y qué archivo de datos se renderizaron, o qué script se ejecutó y su código de salida, y cuánto tardó;
- mientras depuras, dónde está pausado el script y las teclas del depurador;
- en la ventana de proyecto, el dialector y la ventana de ayuda, sus teclas;
- mientras algo se ejecuta en segundo plano (un render, por ejemplo), un indicador que gira (`|` `/` `-` `\`) y lo que se está ejecutando.

## Filtrar una lista o un árbol

Cada árbol y cada lista tiene encima una línea de filtro: `» escribe para filtrar`. Con la lista enfocada, escribe: solo quedan los elementos que contienen lo escrito (un trozo del nombre, da igual mayúsculas o minúsculas), y la línea dice cuántos, `» tpl  5/14`. **Retroceso** quita una letra, **Esc** vacía el filtro (solo entonces Esc cierra un diálogo). **Espacio** conserva su función: plegar, elegir.

En un árbol se ve lo que coincide, las ramas que lo contienen y todo lo que cuelga de un nodo que coincide: filtra por una carpeta o un vendor y verás lo que contiene. La [[Ventana de proyecto|Project Window]] busca en todo el proyecto, también en carpetas que nunca abriste.

![la ventana del proyecto filtrada por tpl: las plantillas de todas las carpetas](images/filter.png)

![escribir en la ventana del proyecto y en el esquema: solo queda lo que coincide](images/filter.gif)

El filtro está en la ventana de proyecto, el [[Esquema|Outline]], el [[árbol de datos|Data Files]], los paquetes de [[Composer|Composer]], las ventanas Mensajes y Buscar en archivos, Vigilancias, Pila de llamadas, la [[Traza del render|Render Trace]], las secciones del [[Dialector|Dialector]] y de la [[configuración de Div|Div Setup]], los archivos de Archivo > Abrir archivo y el historial de las líneas de entrada (ahí, en el marco de la lista). La paleta de comandos, Ayuda > Buscar y el asistente para añadir paquetes de Composer tienen su propia línea de búsqueda.

## Diálogos

Los diálogos funcionan como en Turbo Vision: **Tab** / **Shift+Tab** van de un control al siguiente, **Alt + la letra amarilla** salta a un control, **Enter** pulsa el botón por defecto (también desde una línea de entrada o un grupo de opciones), **Esc** cancela.

**Archivo > Abrir archivo** (F3), **Abrir carpeta** y **Guardar como** están dispuestos como los de Turbo Pascal: la línea del nombre arriba, los archivos de la carpeta debajo sobre cian con su propia barra de desplazamiento, los botones en una columna a la derecha, y un panel abajo con la carpeta (y su comodín) y el archivo bajo la barra, con su tamaño y fecha. Escribe un comodín (`*.php`) para listar otros archivos, el nombre de una carpeta o `..` para ir allí, o una ruta completa. La rueda del ratón mueve la barra de la lista, tres filas por paso, como en toda lista de un diálogo.

![Archivo > Abrir archivo](images/open-file.png)

### Historial de las líneas de entrada

Las líneas de entrada recuerdan lo que aceptaste en ellas, como en Turbo Pascal: el `▐↓▌` a la derecha de una línea abre las entradas anteriores, la más reciente primero. **↓** en la línea (o un clic en la flecha) abre la lista, **Enter** o un clic devuelve una entrada a la línea, **Esc** cierra la lista. Cada tipo de línea tiene su propio historial: nombres de archivo, textos a buscar y a reemplazar, números de línea, los argumentos de un programa, expresiones a vigilar… Una entrada se recuerda cuando el diálogo termina con OK, no con Cancelar, y los historiales se guardan en la configuración para la siguiente sesión.

![el historial del nombre de archivo](images/open-history.png)

## Abrir y guardar archivos

- **Guardar** (**F2**) escribe el archivo entero de una vez: divide lo escribe junto al original y luego lo pone en su lugar, así que un guardado interrumpido nunca deja medio archivo, y el archivo conserva sus permisos.
- Si otro programa cambió el archivo desde que divide lo leyó (un checkout de git, otro editor), **F2** pregunta antes: **Sobrescribir** escribe el texto de divide, **Cancelar** deja el archivo del disco como está y conserva tus cambios en el editor.
- **Guardar como** pregunta antes de reemplazar un archivo que ya existe, y rechaza un archivo abierto en otra ventana.
- Un archivo que no se puede editar como texto no se abre, y un mensaje dice por qué: no es un archivo normal, pasa de 5 MB, es binario o no está en UTF-8 (al guardarlo no se podría escribir como estaba).
- Un archivo conserva sus propios saltos de línea: uno escrito con `\r\n` (los de Windows) se guarda con `\r\n`, uno con `\n` con `\n`, también las líneas que añadas. Un archivo nuevo usa `\n`.
- Un ajuste que no se puede guardar (una carpeta personal de solo lectura) se aplica en la sesión, sin error.

## Colores

**Opciones > Colores** elige el tema de colores:

| Tema | Aspecto |
|---|---|
| **Turbo Pascal** (el de por defecto) | los colores de Turbo Vision: menús y diálogos grises, ventanas azules, texto amarillo |
| **Turbo C** | lo mismo, con las teclas rápidas de menú blanco sobre negro de Turbo C 2.01 |
| **Free Pascal** | la disposición de Turbo Vision con los colores Campbell de Windows Terminal, como se ve hoy el IDE de Free Pascal en Windows |
| **Moderno oscuro** | grises profundos, texto claro y un acento azul, alto contraste |
| **Fósforo blanco** | una pantalla monocroma: blanco y grises sobre negro |
| **Fósforo verde**, **Fósforo verde sobre negro** | fósforo verde, sobre una pantalla verde oscura o sobre negro |
| **Fósforo ámbar**, **Fósforo ámbar sobre negro** | fósforo ámbar, sobre una pantalla ámbar oscura o sobre negro |

Los cinco temas de fósforo tienen un solo tono cada uno, en niveles de luz, como un monitor monocromo. No se apoyan en el color, así que en ellos divide distingue las cosas de otras maneras:
- **Vídeo inverso**, una barra brillante con texto oscuro: la selección, la línea que va a ejecutarse, un error, el elemento de menú o de lista bajo la barra.
- **Luz**: la barra de un error es más brillante que la de un punto de ruptura o la de un aviso; una línea quitada en un diff es más oscura que una añadida.
- **Atributos**: los avisos van subrayados; lo que quitó una mutación y una línea quitada de un diff van tachados; los comentarios en cursiva; las letras rápidas de menús y botones subrayadas.
- **Marcas en el margen del editor**: `►` la línea que va a ejecutarse, `■` un punto de ruptura, y `+`, `-`, `~` las líneas que Git ve añadidas, quitadas encima y cambiadas.
- **Texto**: Mensajes siempre dice `Error` o `Aviso`; los diffs conservan sus `+` y `-`; la ventana de proyecto conserva las `M`, `A`, `?` y `•` de Git.

**Las variantes sobre negro** mantienen la pantalla negra pura (`#000000`) y los mismos niveles de luz para todo lo demás. **Con 16 colores**, un tema de fósforo usa solo el negro y los dos colores ANSI de su tono (el blanco: los grises), así que nunca se vuelve multicolor; cómo se ven depende de la paleta del terminal.

Al recorrer los temas con las flechas, todo el escritorio se pinta en cada uno (también el diálogo y su muestra de una plantilla). **OK** conserva el tema, también para el próximo inicio; **Cancelar** vuelve al que tenías. `divide --palette modern-dark` arranca con un tema sin cambiar el elegido. Las imágenes de este manual usan el tema Free Pascal.

![Opciones > Colores, con la vista previa de Moderno oscuro](images/colors-dialog.png)

![Moderno oscuro](images/theme-modern-dark.png)

![Turbo Pascal](images/theme-turbo-pascal.png)

![Colores de Turbo C y el menú Ventana](images/palette-turbo-c.png)

![Fósforo blanco: el editor con un punto de ruptura (■), la línea que va a ejecutarse (►) y los cambios de Git (+ - ~) en su margen](images/theme-phosphor-white.png)

![Fósforo verde: el editor con un punto de ruptura (■), la línea que va a ejecutarse (►) y los cambios de Git (+ - ~) en su margen](images/theme-phosphor-green.png)

![Fósforo verde sobre negro: el editor con un punto de ruptura (■), la línea que va a ejecutarse (►) y los cambios de Git (+ - ~) en su margen](images/theme-phosphor-green-black.png)

![Fósforo ámbar: el editor con un punto de ruptura (■), la línea que va a ejecutarse (►) y los cambios de Git (+ - ~) en su margen](images/theme-phosphor-amber.png)

![Fósforo ámbar sobre negro: el editor con un punto de ruptura (■), la línea que va a ejecutarse (►) y los cambios de Git (+ - ~) en su margen](images/theme-phosphor-amber-black.png)

### Profundidad de color

divide envía sus colores según el terminal dice que puede mostrarlos: color real cuando lo anuncia (`COLORTERM=truecolor`, Windows Terminal, iTerm2, la mayoría de los terminales de Linux), la paleta de 256 colores si no (`TERM=xterm-256color`), y los 16 colores ANSI en un terminal básico. En 16 colores cada color pasa al que representa en su tema (un verde claro sigue siendo verde claro). El sistema operativo no interviene, solo lo que dice el terminal.

Por ssh o dentro de tmux `COLORTERM` suele perderse y el terminal parece uno de 256 colores. Si puede hacerlo mejor, elige **Color real** en **Profundidad de color** en **Opciones > Colores** (se aplica desde el próximo inicio), o arranca con `divide --colors truecolor`. El diálogo indica lo que recibe ahora el terminal.

## Idioma

divide habla inglés y español. Toma el idioma del sistema (`LANG`, `LC_ALL`…) cuando lo tiene, inglés si no. **Opciones > Idioma** elige otro, y divide lo recuerda; se aplica desde el próximo inicio. Si la elección no se puede guardar, un aviso dice por qué.

![Opciones > Idioma](images/language-dialog.png)

Los menús, diálogos, pistas, mensajes y la línea de estado están traducidos, con teclas rápidas propias en cada idioma (**Alt+A** abre *Archivo*, **Alt+J** abre *Ejecutar*). Las teclas de los comandos no cambian: **F2** guarda y **Ctrl+F9** ejecuta en cualquier idioma. La ayuda sigue a la interfaz: en español, el manual y la documentación de Div se muestran en español (ver [[Ayuda|Help#la-ayuda-en-español]]).

![el menú Ejecutar en español](images/interface-spanish.png)

Para usar otro idioma en una sola ejecución, arranca con `divide --language es` (o `--language en`); la variable `DIVIDE_LANGUAGE` hace lo mismo y se impone a todo lo demás.
