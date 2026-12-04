# Modo web

divide también puede funcionar en un navegador web de tu propio ordenador. Es el mismo divide, con los mismos menús, teclas y ventanas: el navegador muestra un terminal, y cada pestaña ejecuta su propio divide.

![divide en Chromium, servido con --res 120x40](images/web-fixed.png)

## Iniciarlo

```bash
divide --web PROYECTO                         # 127.0.0.1:8000, la pantalla sigue a la ventana del navegador
divide --web 127.0.0.1:9090 --res 120x40 PROYECTO
```

divide muestra una dirección con un token secreto:

```
Serving divide at http://127.0.0.1:9090/?token=...
The address opens once, within 10 minutes; then that browser stays in for 12 hours. Restarting the server gives a new address and shuts every browser out.
Terminal size: 120x40. Press Ctrl+C to stop.
```

Abre esa dirección en tu navegador. El token desaparece enseguida de la barra de direcciones, y una cookie te mantiene dentro.

- `--web` acepta `HOST:PUERTO`, `HOST` o `:PUERTO`. Solo se sirve en las direcciones de este ordenador (`127.0.0.1`, `localhost`, `::1`).
- `--res 120x40` mantiene la pantalla en 120 columnas y 40 filas sea cual sea el tamaño de la ventana; la página ajusta el tamaño de la letra. `--res auto` (por defecto) hace que la pantalla siga a la ventana.
- `--mcp` no va con `--web`.

![--res auto: la pantalla llena la ventana](images/web-auto.png)

## Pestañas y cierre

- Cada pestaña es un divide aparte, hasta 4 a la vez. Una segunda pestaña del mismo navegador se abre con la dirección sin su token.
- **Alt+X** termina el divide de esa pestaña, después de preguntar por los cambios sin guardar, como siempre. La página dice entonces que la sesión terminó.
- Cerrar o recargar una pestaña termina su divide; el navegador pregunta antes.
- **Ctrl+C** donde iniciaste `divide --web` termina el divide de cada pestaña y después el servidor. Los programas que inició una pestaña (un script PHP, el depurador, un servidor de lenguaje) terminan con ella.

## Teclas, ratón y portapapeles

![El menú Buscar, abierto con un clic en la barra de menús](images/web-menu.png)

- Las teclas F, Alt+letra, Ctrl+P y el ratón funcionan como en un terminal. **F5** amplía la ventana: el navegador no recarga la página.
- El navegador se queda con algunas teclas. En divide, usa en su lugar:
  - **Alt+F3** (o **Ventana > Cerrar**) en vez de Ctrl+W, cerrar la ventana;
  - **Ejecutar > Árbol de datos** en vez de Ctrl+T;
  - **Ctrl+Space** en vez de Ctrl+N, autocompletado.
- **Copiar** (Ctrl+C en el editor) llega al portapapeles de tu ordenador. **Pega** con el pegado del propio navegador: el texto llega como si lo escribieras.

## Seguridad

- La dirección se abre una sola vez, en los 10 minutos siguientes. Hasta que la abras, trátala como una contraseña.
- La cookie deja entrar a ese navegador, también en pestañas nuevas, durante 12 horas. Después se rechazan las pestañas nuevas, pero una pestaña ya abierta sigue funcionando hasta que la cierres o detengas el servidor.
- Reiniciar el servidor crea una dirección nueva y deja fuera a todos los navegadores.
- Para usar divide desde otro ordenador, reenvía el puerto por SSH (`ssh -N -L 9090:127.0.0.1:9090 usuario@servidor`) y abre allí la dirección, con el mismo puerto.

## El programa instalado

`divide --web` funciona con el comando `divide` que instala `pip` (`divide.exe` en Windows) y con el programa independiente de una release: cada pestaña vuelve a iniciar ese mismo programa.
