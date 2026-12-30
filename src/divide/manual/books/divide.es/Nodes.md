# Nodes

**Herramientas > Nodes...** muestra las bases de datos de [Divengine Nodes](https://github.com/divengine/nodes) de un proyecto: sus esquemas, sus nodos y los archivos propios de Nodes (estadísticas, referencias, el índice de texto completo, los órdenes). Permite editar un nodo. divide lee los archivos directamente y no ejecuta el PHP del programa.

![Herramientas > Nodes: una base de datos con sus esquemas, los archivos de Nodes de un esquema desplegados (su índice y su orden por edad) y un contacto abierto como JSON](images/nodes.png)

## Cómo guarda Nodes sus datos

Una base de datos de Nodes es una carpeta, la que su programa da como `DIV_NODES_ROOT`. Dentro de ella:

- **Esquemas.** Cada esquema es una carpeta, y los esquemas pueden anidarse: `contacts/archived` es un esquema dentro de `contacts`.
- **Nodos.** Cada nodo es un archivo con el nombre de su id, que guarda el `serialize($node)` de PHP.
- **Archivos propios de Nodes**, junto a los nodos, también serializados:
  - `.stats`: el número de nodos del esquema.
  - `.references`: sus enlaces a otros esquemas.
  - `<id>.idx`: de cada nodo, los lugares donde está indexado.
  - `.index/`: el índice de texto completo, con una carpeta por letra de cada palabra, así que `peter` es `.index/p/e/t/e/r/`.
  - `.order/<etiqueta>/`: un orden, una lista enlazada de `.first` a `.last` por `next` y `previous`.

## Qué lista

- **Bases de datos.** divide las encuentra buscando carpetas cuyas subcarpetas son esquemas: un esquema tiene un archivo `.stats` o `.references`. Deja fuera `vendor/`, `node_modules/` y las carpetas ocultas.
- **Esquemas.** Cada uno muestra su número de nodos y sus referencias, como `contacts (3)  company -> companies`.
- **Archivos de Nodes** de cada esquema, plegados al principio:
  - `.stats` con su cuenta, y `.references`;
  - el `.idx` de cada nodo y en cuántos lugares está indexado;
  - `.index` con sus palabras, y bajo cada palabra los nodos que la tienen;
  - cada orden, `.order/<etiqueta>`, con sus entradas en su orden (valor y nodo), siguiendo `next` desde `.first`.
- **Nodos**, por id.

## Ver y editar

| Tecla | |
|---|---|
| **Intro** / doble clic | en un nodo, lo abre como JSON en una ventana propia, a la derecha del árbol. En uno de los archivos de Nodes, lo abre como JSON, en solo lectura. |
| **Ctrl+U** | el nodo o el archivo **tal como está guardado**: el texto `serialize()` de su archivo, en solo lectura. Un byte NUL, que PHP escribe en el nombre de una propiedad privada o protegida, se muestra como `\0`. Ctrl+U funciona en el árbol y en la ventana de un nodo. |
| **F2** | en la ventana de un nodo, escribe el nodo en su archivo |
| **Espacio**, **Derecha**, **Izquierda** | despliegan y pliegan un esquema, un grupo o un orden |
| **Ctrl+R** | vuelve a leer las bases de datos |
| escribir | la línea de filtro deja las filas que contienen lo que escribes (ver [[El escritorio|The Desktop]]) |

![Un nodo tal como está guardado: el texto serialize() de su archivo, junto al árbol](images/nodes_stored.png)

El JSON es una vista del valor guardado:
- Los arrays de PHP con claves 0, 1, 2... en orden son listas JSON, y los demás arrays son objetos.
- Los números, textos, booleanos y null son ellos mismos.
- Un objeto aparece con su clase en `"@class"`. El nombre de una propiedad privada empieza por `-Clase-`, y el de una protegida por `#`.

**Qué escribe F2.** F2 serializa el JSON como lo haría el `serialize()` de PHP y lo escribe en el archivo del nodo:
- Antes toma el bloqueo propio de Nodes, el mismo que toma Nodes para un nodo, para no pisar a un programa que esté usando la base de datos mientras escribe.
- El archivo se reemplaza de una vez.
- Si otro programa cambió el nodo desde que lo abriste, divide pregunta antes de sobrescribirlo.

**Qué no escribe:**
- Un nodo que contiene un objeto PHP, un enum o una referencia se abre en solo lectura: reescribirlo desde JSON lo cambiaría.
- Los archivos propios de Nodes son de solo lectura.
- Una edición hecha en divide no ejecuta los triggers ni los indexadores del programa, que solo existen mientras el programa se ejecuta. Así que el índice de texto completo y los órdenes no se actualizan: el programa los actualiza la próxima vez que escribe el nodo, o cuando reconstruye su índice.

**Guardar como** escribe una copia del texto de la ventana en un archivo; el nodo sigue donde estaba.
