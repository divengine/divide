# Ways

**Herramientas > Ways...** lista los puntos de control de un proyecto que usa [Divengine Ways](https://github.com/divengine/ways): sus ways, los controladores que ejecutan, sus hooks y sus reglas. divide los lee de los archivos PHP del proyecto sin ejecutar nada, así que la lista es lo que dice el código. Las ways que solo existen cuando el programa se ejecuta (creadas en un bucle, o en un archivo incluido con una ruta calculada) son cosa del depurador: **Depurar > Bibliotecas Divengine** muestra lo que registró una ejecución (ver [[Depurar PHP|Debugging PHP]]).

![Herramientas > Ways: las ways, los controladores, los hooks y las reglas de un proyecto pequeño, con una way desplegada](images/ways.png)

## Qué lista

- **Ways.** Cada `ways::listen(...)`, y cada comentario `#listen` o `#listen@Método` de un controlador, con:
  - sus métodos: `GET`, `POST`, `POST|PUT` para `post-put://...`, `any` para un patrón sin esquema (responde al método de la propia petición);
  - el patrón tal como está escrito;
  - el controlador: `home@Contact`, `home` (su método `Run`), `closure`, o un callable tal como está escrito;
  - su id, cuando no es el del controlador (`#hello`), y sus reglas entre corchetes.

  Un patrón calculado al ejecutar, como `API_PREFIX . "/status"`, se muestra tal como está escrito, con `?` como método y *(dinámico)*.
- **Controladores.** Las clases que se declaran con las propiedades en comentarios de Ways (`#id = home`, `#listen = /home`), leídas como las lee `ways::register`. Tras cada una, el `ways::register(...)` que la nombra, o *sin registrar*.
- **Hooks.** Cada `ways::hook(...)`: su momento (*before include*, *before run*, *before output*, *after run*) y su controlador.
- **Reglas.** Cada `ways::rule(...)`.
- **Archivos registrados no encontrados.** Un `ways::register(...)` cuyo archivo no está en el proyecto.

divide reconoce la clase como `ways`, `\divengine\ways`, o un nombre dado con `use divengine\ways as W`. Deja fuera `vendor/`, `node_modules/` y las carpetas ocultas.

## Ir al código

| Tecla | |
|---|---|
| **Enter** / doble clic | en una way, el código de su controlador: la closure, o el método de una clase registrada. Si no se conoce el código (un controlador que divide no encontró), el lugar donde se escucha la way. En un controlador, un hook o una regla, donde está escrito. |
| **Espacio**, **Derecha**, **Izquierda** | desplegar una way en sus dos lugares, *escuchado en* (o *declarado en*, para un comentario) y *código*, y plegarla de nuevo; plegar o desplegar un grupo |
| **Ctrl+R** | leer de nuevo el proyecto |
| escribir | la línea de filtro deja las filas que contienen lo que escribes (ver [[El escritorio|The Desktop]]) |

Cuando una way nombra un método que su clase no tiene, como `home@About` sin método `About`, su fila *código* dice *método no encontrado* y va al archivo de la clase.
