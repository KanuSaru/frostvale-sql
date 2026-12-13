# Frostvale SQL

[![tests](https://github.com/KanuSaru/frostvale-sql/actions/workflows/tests.yml/badge.svg)](https://github.com/KanuSaru/frostvale-sql/actions/workflows/tests.yml)

[English](README.md) · **Español**

**[Juega en frostvale.erickdonado.com](https://frostvale.erickdonado.com/es/)** (el servidor se duerme cuando nadie juega, así que la primera visita puede tardar hasta un minuto)

Un reto de SQL navideño: 15 retos en el taller de Santa (duendes, juguetes, pedidos, renos y rutas del trineo), de un `SELECT` básico a `WITH RECURSIVE`, con clasificación en vivo, equipos y clases. Se juega cada año del **1 de diciembre a las 00:00 al 1 de enero a las 00:00, hora de Colombia (UTC−5)**. Funciona completo en inglés y en español, base de datos incluida.

- Frontend estático en `docs/` (GitHub Pages): un editor SQL con resaltado y autocompletado, un diagrama de la base de datos y [sql.js](https://sql.js.org) (una copia servida desde `docs/vendor/`, con jsDelivr como respaldo) en un worker en segundo plano para probar consultas en el navegador (una consulta que pasa de 3 segundos se detiene en vez de congelar la página).
- Backend FastAPI en `backend/` (Render, con Postgres en Neon): califica cada envío en el servidor y guarda jugadores, equipos, clases y puntajes en SQLite o Postgres.

## Cómo funciona

| Nivel | Retos | Puntos por reto | Con la pista 2 |
|---|---|---|---|
| Básico | 1–3 | 100 | 75 |
| Intermedio | 4–9 | 200 | 150 |
| Avanzado | 10–13 | 300 | 225 |
| Experto | 14–15 | 500 | 375 |

- **Puntaje.** Cada reto suma una vez. Los intentos fallidos no restan. Si hay empate, gana quien llegó primero a ese puntaje.
- **Pistas.** La primera es gratis. La segunda es más específica y le quita el 25% a ese reto (se configura por temporada con `hint_penalty`).
- **Verificación oculta.** Cada respuesta se ejecuta con los datos que ven los jugadores y con un segundo conjunto oculto con las mismas tablas. Solo cuenta si acierta en ambos, así que escribir el resultado a mano no pasa.
- **Retroalimentación.** Las respuestas incorrectas dicen qué falla sin revelar la respuesta: filas que faltan, filas de más, repetidas, columnas en otro orden, filas distintas o el orden. La página además marca en el resultado del jugador las filas repetidas, la primera fila fuera de lugar o las columnas de más.
- **Después de resolver.** El jugador ve una explicación del concepto y una solución de referencia.
- **Equipos.** Hasta cuatro jugadores (`TEAM_MAX_SIZE`) comparten un código. El equipo suma cada reto una vez, desde que lo resuelve un integrante estando en el equipo.
- **Enlaces a un reto.** `/es/challenges/7/` abre el reto 7 (y `/challenges/7/` en inglés), así puedes compartir un enlace directo a él; `/es/leaderboard/` y `/es/groups/` abren esas pestañas. Los enlaces antiguos con `#challenges/7` siguen funcionando. Alt+↑ y Alt+↓ (⌥ en Mac) pasan de un reto a otro.
- **Clases.** Cualquiera puede crear una clase, para un curso, un club o un grupo de amigos, y compartir el código. Los miembros ven la clasificación de la clase; quien la creó además ve una tabla de quién resolvió cada reto, quién se atascó y quién usó la pista 2. Sirve durante la temporada y después, como práctica.
- **Calentamiento.** Quien entra por primera vez recibe tres pasos con Probar (correr una consulta, ver un error, contar filas) antes del reto 1. No da puntos y se puede saltar.
- **Ayudas del editor.** Formatear (Shift+Alt+F) ordena la consulta por cláusulas, y cada reto guarda en el navegador tus últimos 10 envíos, listos para volver a cargarlos.
- **Instalable, y Probar funciona sin conexión.** El sitio es una PWA. Sin conexión abre la temporada de la última visita, así que Probar sigue funcionando, y la página Acerca de también abre; enviar y la clasificación necesitan el servidor.
- **Guía rápida de SQL.** Junto al editor: ejemplos desde `WHERE` hasta funciones de ventana y `WITH RECURSIVE`, que pasan al editor con un clic.
- **Tarjeta para compartir.** El jugador puede descargar o compartir una imagen con su alias, retos resueltos, puntos, puesto e insignias. Al cerrar la temporada se vuelve un resumen con el puesto final y el reto más difícil que resolvió.
- **Competencia.** Insignias (primero en resolver, al primer intento, nivel completo, todos los retos, sin segundas pistas), clasificación en vivo que marca quién subió, porcentaje de acierto por reto, progreso por nivel y clasificación final con podio y estadísticas.
- **Al cerrar la temporada.** Cada temporada queda en línea como práctica: las soluciones, las pistas pagas y las explicaciones se vuelven públicas, y las respuestas se califican sin sumar puntos.
- No hay correo ni contraseña: al registrarse, cada jugador recibe un código de acceso.

### Idiomas

- La interfaz, los enunciados, las pistas, las explicaciones y los mensajes del servidor están en inglés (por defecto) y en español. El nombre del proyecto queda en inglés en los dos.
- **Cada idioma tiene su propia base de datos.** Las mismas filas y las mismas respuestas, traducidas: en inglés se consulta `elves`, `toys` y `'Frozen Lake'`; en español, `duendes`, `juguetes` y `'Lago Helado'`. Cada envío indica para qué idioma se escribió y se califica contra la respuesta de ese idioma.
- El sitio en español vive bajo `/es/`, como erickdonado.com. A cada visitante se le lleva a su idioma: el que eligió antes, si no el primero entre español e inglés de su navegador, y si no inglés; los rastreadores se quedan en la dirección. Los mensajes del servidor siguen `?lang=` o `Accept-Language`, y si no, quedan en inglés.

## Cada diciembre

Cada Navidad es una temporada propia, con sus propios retos y su propia clasificación:

| Carpeta de la temporada | Abre | Cierra |
|---|---|---|
| `christmas-2026` | 2026-12-01 00:00 (UTC−5) | 2027-01-01 00:00 (UTC−5) |
| `christmas-2027` | 2027-12-01 00:00 (UTC−5) | 2028-01-01 00:00 (UTC−5) |

- **Antes del 1 de diciembre** el sitio muestra la próxima temporada con una cuenta regresiva. Ya se puede crear la cuenta, leer los enunciados y probar consultas, pero los envíos abren al inicio.
- **Durante diciembre** los envíos suman puntos y la clasificación está en vivo.
- **Desde el 1 de enero** la temporada cierra: la clasificación final queda publicada, junto con las soluciones, las pistas pagas y las explicaciones. Queda como práctica: las respuestas se siguen calificando, pero no suman.
- **El año siguiente** agrega una carpeta nueva con retos nuevos (ver abajo). Su clasificación empieza vacía, y los años anteriores quedan en el selector de temporada como práctica.

## Temporadas

Cada temporada es una carpeta en `backend/seasons/<id>/`:

```
season.json        nombres, fechas (con zona horaria), niveles, hint_penalty y los 15 enunciados públicos
schema.en.sql      sentencias CREATE TABLE          schema.es.sql
data.en.sql        las filas que ven los jugadores   data.es.sql
```

Su **clave de respuestas** es privada y nunca va al repositorio: `backend/private/<id>.json` (ignorado por git) en local, o la variable `SEASON_SECRETS` en producción. Contiene:

```json
{
  "solutions":    {"en": {"1": "SELECT ..."}, "es": {...}},
  "hidden_data":  {"en": "INSERT INTO ...", "es": "INSERT INTO ..."},
  "hints":        {"en": {"1": "la pista paga"}, "es": {...}},
  "explanations": {"en": {"1": "por qué funciona"}, "es": {...}},
  "checks":       [{"lang": "es", "challenge": 11, "sql": "otra consulta correcta", "expect": "correct"}]
}
```

`checks` es opcional: consultas extra que califican las pruebas, como otras soluciones correctas o respuestas incorrectas con la retroalimentación que deberían recibir (`order`, `missing_rows`, `hidden_mismatch`…). Van aquí y no en las pruebas, para que ninguna respuesta quede en el repositorio.

Para una temporada nueva, agrega una carpeta con retos nuevos y su clave de respuestas, y corre las pruebas. Verifican que todo esté traducido, que los dos idiomas tengan las mismas filas, que cada respuesta de referencia devuelva filas y cambie entre los datos visibles y los ocultos, y que ningún orden esperado dependa de empates. Luego corre `python tools/pages/make_pages.py`, que reescribe las fechas, los niveles y los temas de la temporada en las páginas, las páginas Acerca de, `docs/llms.txt` y los datos estructurados (`test_pages.py` falla hasta que lo hagas), y actualiza `SEASON_SECRETS`. El sitio abre la temporada activa, o la próxima, o la más reciente; cuando hay más de una aparece un selector.

En los datos ocultos, conserva los nombres, lugares e ids que menciona un enunciado (aquí el Gran Duende Bartolomé, Pícara, el Polo Norte y el Lago Helado), para que una consulta que los busque siga siendo correcta.

## Estructura

```
backend/
  app/
    seasons.py   carga las carpetas de temporada y las claves de respuestas
    judge.py     ejecuta consultas en SQLite aislado, con datos visibles y ocultos
    service.py   las reglas del juego: puntaje, pistas, equipos, clases, estadísticas
    store.py     almacenamiento, el mismo SQL en SQLite y Postgres
    db.py        el adaptador SQLite / Postgres
    main.py      rutas FastAPI (envoltorios delgados sobre service.py)
    i18n.py      mensajes del servidor en inglés y español
    config.py    variables de entorno
  seasons/       una carpeta por temporada (pública)
  private/       claves de respuestas (ignoradas por git)
  tests/         test_core.py (biblioteca estándar), test_api.py y test_pages.py (pytest)
  pack_secrets.py
docs/            el sitio: index.html, styles.css, config.js, js/ (app, editor, diagrama, motor SQL, i18n),
                 una copia generada de index.html por dirección (es/, challenges/N/, leaderboard/, groups/),
                 about/ y es/about/ (páginas simples sobre el juego),
                 vendor/sql.js, fonts/, los íconos y og.png (la vista previa del enlace)
                 manifest.webmanifest y sw.js (instalable, Probar funciona sin conexión)
                 robots.txt, sitemap.xml y llms.txt (para buscadores y asistentes de IA)
e2e/             prueba en navegador contra el API real
tools/og/        el generador de la vista previa del enlace (python tools/og/make_og.py)
tools/pages/     escribe las páginas de arriba, llms.txt, el sitemap y los datos estructurados a partir de index.html,
                 i18n.js y la temporada: córrelo de nuevo si cambias alguno (python tools/pages/make_pages.py)
tools/icons/     los íconos de la app (python tools/icons/make_icons.py)
```

## Correr en local

```bash
cd backend
mkdir -p private && cp /ruta/a/christmas-2026.json private/   # la clave de respuestas
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m unittest tests.test_core   # reglas del juego
pytest                               # rutas HTTP
uvicorn app.main:app --reload
```

En otra terminal:

```bash
cd docs && python -m http.server 5500
```

Abre http://localhost:5500 (en español, http://localhost:5500/es/, una vez elegido el español o con el navegador en español). En `localhost` el sitio apunta solo a `http://127.0.0.1:8000`. Para la prueba en navegador: `pip install playwright && python -m playwright install chromium && python e2e/test_site.py`. La revisión de accesibilidad se corre igual: `python e2e/test_a11y.py`.

## Desplegar

### 1. Backend en Render, base de datos en Neon

Los dos tienen planes gratuitos. El servidor gratuito de Render se duerme tras 15 minutos sin visitas, y la primera petición tarda entonces cerca de un minuto mientras despierta (la página lo avisa). Su disco se borra en cada reinicio, así que los puntajes viven en Postgres en Neon.

1. **Neon:** crea un proyecto (elige **AWS US East 1**, junto a la región Virginia de Render) y copia su cadena de conexión, `postgresql://...?sslmode=require`. Las tablas se crean al arrancar.
2. **Render:** **New → Blueprint** y elige este repo. [`render.yaml`](render.yaml) crea el servicio desde `backend/Dockerfile`, con su chequeo de salud, su región y `ALLOWED_ORIGINS`, y genera `ADMIN_TOKEN`. Pide dos valores:

   | Variable | Valor |
   |---|---|
   | `SEASON_SECRETS` | la salida de `cd backend && python pack_secrets.py` (todas las claves, comprimidas en una línea) |
   | `DATABASE_URL` | la cadena de conexión de Neon |

   Opcionales, en la pestaña **Environment** del servicio: `TEAM_MAX_SIZE` (por defecto `4`) y los límites `SUBMITS_PER_MINUTE`, `REGISTRATIONS_PER_HOUR`, `GROUP_ACTIONS_PER_HOUR` (por defecto 15, 5 y 20).

   `TRUSTED_PROXY_HOPS` (por defecto `1`) es cuántos proxies delante del servidor añaden una entrada a `X-Forwarded-For`; debe coincidir con ese número (Render: 1). Los límites por IP usan la entrada que añadió el más externo de ellos, contando desde la derecha, porque lo que haya a su izquierda es lo que el cliente quiso enviar. `0` ignora la cabecera y usa la dirección de la conexión (para un servidor sin proxy delante).
3. Comprueba `https://frostvale-sql.onrender.com/api/health`. Cada push a `main` que toque `backend/` lo vuelve a desplegar.

Los límites de uso se guardan en la base de datos, así que se mantienen entre reinicios. Cualquier servicio que corra un Dockerfile sirve igual: sin `DATABASE_URL` el servidor usa SQLite en `DB_PATH`, que necesita un disco persistente. El contenedor corre con un usuario sin privilegios (uid 10001), así que monta ese disco en `/srv` (el `DB_PATH` por defecto es `/srv/frostvale.db`) o deja que ese uid pueda escribir en su carpeta.

### 2. Frontend en GitHub Pages

1. Pon la URL de Render en `docs/config.js`.
2. En GitHub: **Settings → Pages → Deploy from a branch**, rama `main`, carpeta `/docs`.
3. Sírvelo desde un dominio propio: sus direcciones y archivos empiezan en `/` (`/challenges/3/`, `/es/`, `/styles.css`), así que no funciona bajo `https://<usuario>.github.io/frostvale-sql/`. Crea un registro `CNAME` que apunte a `<usuario>.github.io`, escribe el dominio en **Settings → Pages → Custom domain** (queda guardado en `docs/CNAME`) y agrégalo a `ALLOWED_ORIGINS` en Render. Este está en `https://frostvale.erickdonado.com`.

### 3. Integración continua

Agrega el secreto `SEASON_SECRETS` en **Settings → Secrets and variables → Actions**. Cada push corre las reglas del juego en SQLite y en Postgres, las pruebas de FastAPI y una prueba en navegador de la página real contra el API real, más una revisión de accesibilidad con axe-core de sus estados principales (`e2e/test_a11y.py`, WCAG 2.1 AA, falla ante problemas graves o críticos). Un job de Lighthouse, que no necesita el secreto, exige a la página los puntajes de `lighthouserc.json`: rendimiento y buenas prácticas 90+, accesibilidad y SEO 95+.

### 4. Mantener el API despierto en diciembre

[`keep-warm.yml`](.github/workflows/keep-warm.yml) consulta `/api/health` cada 5 minutos de 07:00 a 23:00 hora de Colombia durante la temporada (del 1 de diciembre al 1 de enero), para que quien juegue de día no espere a que el servidor despierte. No corre todo el día porque las 750 horas gratuitas al mes de Render se comparten entre todos los servicios gratuitos de la cuenta, y si se acaban, todos quedan suspendidos hasta el mes siguiente: esta franja gasta unas 500 horas y deja el resto para los demás servicios. Para cambiar el horario, edita sus líneas `cron` (están en UTC); para detenerlo, desactiva el workflow en la pestaña **Actions**. La variable de repositorio opcional `API_URL` lo apunta a otro servidor. GitHub desactiva los workflows programados de un repo público tras 60 días sin actividad, así que antes de diciembre comprueba en la pestaña **Actions** que siga activo.

### 5. Copias de seguridad nocturnas en diciembre

[`backup.yml`](.github/workflows/backup.yml) copia la base de datos cada noche de la temporada a las 03:17 hora de Colombia, del 1 de diciembre al 7 de enero (la primera semana de enero guarda las clasificaciones finales). Necesita dos secretos en **Settings → Secrets and variables → Actions**:

| Secreto | Valor |
|---|---|
| `DATABASE_URL` | la cadena de conexión de Neon (la directa, sin `-pooler` en el host, es la que Neon recomienda para `pg_dump`) |
| `BACKUP_PASSPHRASE` | una frase de paso larga y aleatoria (`openssl rand -base64 32`); guarda una copia fuera de GitHub, porque sin ella las copias no se pueden leer |

Si falta alguno, la ejecución se omite con un aviso. Instala `pg_dump` 17 desde el repositorio apt de PostgreSQL (uno más nuevo si el servidor de Neon lo es), hace un volcado `--format=custom --no-owner --no-privileges`, lo cifra con GPG (AES-256) y comprueba que se descifra, y lo sube como el artefacto `db-AAAA-MM-DD`, que se guarda 30 días. Va cifrado porque este repo es público: cualquiera con sesión en GitHub puede descargar los artefactos de los workflows de un repo público, y el volcado tiene alias, colegios y hashes de tokens de los jugadores. Para hacer una copia fuera del horario, córrelo desde la pestaña **Actions** (**Run workflow**).

Para restaurar, descárgala y descífrala, y cárgala primero en una [rama de Neon](https://neon.com/docs/introduction/branching), revísala ahí y solo entonces en la principal:

```bash
gh run list --workflow backup.yml                 # busca la ejecución
gh run download <run-id> -n db-2026-12-24         # trae frostvale.dump.gpg
gpg -d -o frostvale.dump frostvale.dump.gpg       # pide BACKUP_PASSPHRASE
pg_restore --clean --if-exists --no-owner -d "$BRANCH_DATABASE_URL" frostvale.dump
```

`--clean` borra las tablas antes de recrearlas, así que se reemplaza lo que tenga la base de datos de destino.

## Moderación

Para suspender a un jugador (desaparece de las clasificaciones y estadísticas y no puede jugar):

```bash
curl -X POST https://TU-DOMINIO/api/admin/players/ALIAS/ban \
  -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" \
  -d '{"banned": true}'
```

Con `{"banned": false}` se reactiva.

## API

Las rutas marcadas con 🔑 requieren `Authorization: Bearer <código de acceso>`; (🔑) significa opcional. `{sid}` es el id de una temporada.

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/health` | Estado del servicio |
| GET | `/api/seasons` | Todas las temporadas con su estado, y cuál es la actual |
| GET | `/api/seasons/{sid}` | Las dos bases con metadatos de tablas, enunciados, pistas gratis y estadísticas; al cerrar, también soluciones, pistas pagas, explicaciones y un resumen |
| GET | `/api/seasons/{sid}/stats` | Quién resolvió, quién lo intentó y quién resolvió primero cada reto |
| GET | `/api/seasons/{sid}/leaderboard?kind=players\|teams` | Top 100 |
| GET | `/api/seasons/{sid}/me` 🔑 | Puntos, puesto, retos resueltos, pistas usadas, progreso por nivel, insignias, equipo y clases |
| POST | `/api/seasons/{sid}/submit` 🔑 | Califica `{challenge_id, sql, lang}` |
| POST | `/api/seasons/{sid}/hints` (🔑) | La pista paga de `{challenge_id, lang}` |
| GET | `/api/seasons/{sid}/challenges/{id}/review` (🔑) | Explicación y solución de referencia, al resolver o al cerrar la temporada |
| GET | `/api/seasons/{sid}/classes/{id}` 🔑 | Clasificación de la clase; quien la creó también recibe la tabla de progreso |
| POST | `/api/players` | Registra `{alias, school}` y devuelve el código de acceso |
| POST | `/api/teams` 🔑 · `/api/teams/join` 🔑 · `/api/teams/leave` 🔑 | Crear con `{name}`, unirse con `{code}`, salir |
| POST | `/api/classes` 🔑 · `/api/classes/join` 🔑 · `/api/classes/{id}/leave` 🔑 | Crear con `{name}`, unirse con `{code}`, salir |

Los errores llegan como `{"detail": "mensaje en el idioma del jugador", "code": "codigo_interno"}`. La documentación interactiva queda en `/docs` del backend.

## Licencia

MIT
