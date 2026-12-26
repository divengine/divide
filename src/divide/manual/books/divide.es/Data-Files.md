# Archivos de datos

Los archivos `.json` (y los archivos `.dialect`) son **Div JSON**: todo lo que acepta el `jsonDecode()` de Div. Es decir, JSON más:

- referencias como valores: `"author": $site.owner`;
- comillas simples, claves sin comillas, comas finales;
- comentarios.

![los datos como árbol: plegar, editar un valor, solo ese valor cambia en el JSON](images/data.gif)

## Como código

El editor resalta claves, cadenas, números, constantes y referencias, y valida mientras escribes: un error se pinta en su sitio y la línea de estado dice `JSON [!] line 6, col 47: unexpected 'r', expected a value`. Cuando todo está bien dice `JSON correcto`, y cuántas referencias usa el archivo.

![un error de JSON mientras se escribe](images/data-code.png)

## Como árbol

**Ctrl+T** convierte el mismo buffer en un árbol. Desde una plantilla, Ctrl+T abre el árbol de su archivo de datos (y crea `page.json` si aún no existe). Ctrl+T de nuevo vuelve al código.

![el árbol de datos](images/data-tree.png)

| Tecla | |
|---|---|
| **Enter** | editar el elemento: clave, tipo, valor |
| **Ins** | añadir un elemento: dentro de un objeto o array, o después de un valor simple |
| **Supr** | eliminar el elemento |
| **Ctrl+↑ / Ctrl+↓** | mover el elemento arriba / abajo |
| **Ctrl+Z / Ctrl+Y** | deshacer / rehacer (con el historial del editor de código) |
| **F2** | guardar |

El diálogo de edición te deja cambiar el tipo además del valor: Texto, Número, Verdadero, Falso, Nulo, Referencia, Objeto, Array.

![edición de un elemento](images/data-tree-edit.png)

El árbol y el código son un solo buffer: escribir en el código reconstruye el árbol (mientras el JSON está roto, se queda el último árbol bueno y se rechaza la edición hasta que se arregle), y cada edición del árbol es una sola edición del código (Ctrl+Z la deshace). **Enter** cambia solo ese elemento en el código: su valor, y su clave si la renombraste; el resto queda como lo escribiste, comentarios y formato incluidos. Añadir, borrar y mover reescriben el código como JSON estándar, manteniendo las referencias sin comillas; si el archivo usa comentarios, comillas simples o claves sin comillas, que una reescritura eliminaría, divide pregunta antes.

## Contra un JSON Schema

El modelo de un generador (`model/package_info.json`) es JSON que el generador valida cuando se ejecuta el Flow: un tipo que no existe solo se descubre entonces. Dale al modelo un [JSON Schema](https://json-schema.org/) y divide lo comprueba mientras escribes:

```json
{"schemas": {"model/*.json": "schemas/model.schema.json"}}
```

Eso es `.div/schemas.json`, en el proyecto. Cada patrón es relativo al proyecto, con `/`: `*` y `?` se quedan dentro de una carpeta, y `**/` cruza cualquier número de carpetas. El primer patrón que coincide con un archivo nombra su esquema, una ruta relativa al proyecto. Un archivo también puede nombrar su propio esquema con `"$schema"`, como ruta relativa al archivo. Ese va primero, y un `"$schema"` que es una URL se deja a los patrones.

Cuando haces una pausa al escribir, divide valida el archivo contra su esquema, en el draft que nombra el esquema (2020-12 por defecto). Cada problema se marca en su valor, con su ruta, y la [[ventana Mensajes|Checking Templates]] lo lista:

```
model/package_info.json(9,39): Error: fields[3].type: 'integer' is not one of ['string', 'int', 'float', 'bool']
```

**Alt+F9** comprueba en el acto, y **Alt+F8** va al siguiente problema. Guardar un esquema o `.div/schemas.json` vuelve a comprobar los archivos JSON abiertos. `.div/schemas.json` también se comprueba mientras lo editas: un patrón absoluto o que sale del proyecto, o un esquema que no existe.

El esquema también completa el archivo mientras escribes:

- Escribe `"` donde va una clave y la lista ofrece las propiedades del objeto, cada una con su tipo y si es *obligatoria*. Las claves que el objeto ya tiene no aparecen.
- Escribe `"` donde va un valor, o empieza una palabra ahí, y la lista ofrece los valores que el esquema permite: los de un `enum` o un `const`, y `true`, `false` y `null` cuando el tipo los admite.
- **Ctrl+Space** abre la lista en cualquier sitio y escribe las comillas por ti.
- Funciona aunque el texto todavía no sea JSON válido, y sigue `$ref`, `allOf`, `anyOf`, `oneOf`, `items` y `patternProperties`.
- Un archivo de más de 64 KiB solo se completa con Ctrl+Space.

Consulta también [[Compleción|Completion#archivos-json-con-esquema]].

Qué lee y qué no:

- Solo los archivos del proyecto, de hasta 1 MiB cada uno. Un esquema fuera del proyecto, también a través de un enlace, se rechaza, y no se escribe nada.
- Un `$ref` a otro archivo del proyecto se lee. Un `$ref` a una URL nunca se descarga: un problema dice que no se resuelve.
- Un esquema que falta, que no es JSON o que no es un JSON Schema válido es un problema. Aparece en el `"$schema"` del archivo, o en su primera línea cuando `.div/schemas.json` nombra el esquema. Un archivo que no es JSON válido recibe su error de sintaxis.
- `format` no se comprueba. Un archivo JSON sin esquema, o fuera del proyecto, no se comprueba.

La validación propia del generador se mantiene: el esquema es lo que divide comprueba mientras editas. El generador de ejemplo (`examples/generator`) tiene uno, `schemas/model.schema.json`, para los archivos de `model/`.
