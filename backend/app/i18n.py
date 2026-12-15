"""Player-facing messages in English and Spanish.

The API picks the language from `?lang=` or the `Accept-Language` header and
falls back to English. To add a language, add its code to LANGS and a
translation to every message here, in each season and in docs/js/i18n.js.
"""
from __future__ import annotations

LANGS = ("en", "es")
DEFAULT_LANG = "en"

MESSAGES: dict[str, dict[str, str]] = {
    # Judge: running the query
    "empty": {
        "en": "The query is empty.",
        "es": "La consulta está vacía.",
    },
    "too_long": {
        "en": "The query is too long (maximum {max} characters).",
        "es": "La consulta es demasiado larga (máximo {max} caracteres).",
    },
    "one_statement": {
        "en": "Send a single query, not several statements separated by semicolons.",
        "es": "Envía una sola consulta, sin varias sentencias separadas por punto y coma.",
    },
    "timeout": {
        "en": "The query took longer than {seconds} s. Is there a recursion with no stopping condition?",
        "es": "La consulta tardó más de {seconds} s. ¿Hay una recursión sin condición de parada?",
    },
    "not_allowed": {
        "en": "That statement isn't allowed here (ATTACH, DETACH and PRAGMA are blocked).",
        "es": "Esa instrucción no está permitida aquí (ATTACH, DETACH y PRAGMA están bloqueados).",
    },
    "too_many_rows": {
        "en": "The query returns more than {max} rows. No challenge needs that many.",
        "es": "La consulta devuelve más de {max} filas. Ningún reto necesita tantas.",
    },
    "sqlite": {
        "en": "{detail}",
        "es": "{detail}",
    },
    # Judge: comparing results
    "no_rows": {
        "en": "The query returns no rows. Every challenge asks for a SELECT.",
        "es": "La consulta no devuelve filas. Cada reto pide un SELECT.",
    },
    "column_count": {
        "en": "Your query returns {got} column(s) and {expected} are expected ({columns}).",
        "es": "Tu consulta devuelve {got} columna(s) y se esperan {expected} ({columns}).",
    },
    "column_order": {
        "en": "The values are right, but the columns are in a different order. Expected: {columns}; yours: {got}.",
        "es": "Los valores son correctos, pero las columnas están en otro orden. Se espera: {columns}; tu consulta: {got}.",
    },
    "row_count": {
        "en": "Your query returns {got} row(s); the answer has {expected}.",
        "es": "Tu consulta devuelve {got} fila(s); la respuesta tiene {expected}.",
    },
    "missing_rows": {
        "en": "Your query returns {got} row(s); the answer has {expected}. The rows you have are right, but some are missing: check your filters and JOIN types.",
        "es": "Tu consulta devuelve {got} fila(s); la respuesta tiene {expected}. Las filas que tienes son correctas, pero faltan algunas: revisa tus filtros y el tipo de JOIN.",
    },
    "extra_rows": {
        "en": "Your query returns {got} row(s); the answer has {expected}. Some of your rows shouldn't be there: check your filters.",
        "es": "Tu consulta devuelve {got} fila(s); la respuesta tiene {expected}. Algunas de tus filas sobran: revisa tus filtros.",
    },
    "duplicate_rows": {
        "en": "Your query returns {got} row(s); the answer has {expected}. The extra rows are duplicates: check your JOIN conditions or use DISTINCT.",
        "es": "Tu consulta devuelve {got} fila(s); la respuesta tiene {expected}. Las filas de más están repetidas: revisa las condiciones del JOIN o usa DISTINCT.",
    },
    "rows_differ": {
        "en": "{wrong} of your {total} rows don't match the answer. Check your filters, joins or calculations.",
        "es": "{wrong} de tus {total} filas no coinciden con la respuesta. Revisa filtros, joins o cálculos.",
    },
    "order": {
        "en": "The rows are right, but the order isn't. Check your ORDER BY.",
        "es": "Las filas son correctas, pero el orden no. Revisa tu ORDER BY.",
    },
    "hidden_mismatch": {
        "en": "Right answer on this data, but not on the hidden check data, which has other rows and edge cases. Compute the result from the tables, without typed-in names, numbers or rows, and check limits such as < vs <= or a depth cap.",
        "es": "Respuesta correcta con estos datos, pero no con los datos ocultos de verificación, que tienen otras filas y casos límite. Calcula el resultado a partir de las tablas, sin escribir nombres, números o filas a mano, y revisa los límites, como < frente a <= o un tope de profundidad.",
    },
    "correct": {
        "en": "Correct!",
        "es": "¡Correcto!",
    },
    "closed_no_points": {
        "en": "The season has ended, so this is practice and doesn't add points.",
        "es": "La temporada ya cerró, así que esto es práctica y no suma puntos.",
    },
    # Accounts and seasons
    "need_auth": {
        "en": "You need to join the season or paste your access code.",
        "es": "Necesitas registrarte o pegar tu código de acceso.",
    },
    "bad_token": {
        "en": "That access code doesn't exist.",
        "es": "Ese código de acceso no existe.",
    },
    "banned": {
        "en": "This account was suspended by the organizers.",
        "es": "Esta cuenta fue suspendida por los organizadores.",
    },
    "season_not_found": {
        "en": "That season doesn't exist.",
        "es": "Esa temporada no existe.",
    },
    "no_challenge": {
        "en": "That challenge doesn't exist.",
        "es": "Ese reto no existe.",
    },
    "season_pending": {
        "en": "The season starts on {start}.",
        "es": "La temporada empieza el {start}.",
    },
    "slow_down": {
        "en": "You're going too fast. Wait a minute and try again.",
        "es": "Vas muy rápido. Espera un minuto e intenta de nuevo.",
    },
    "alias_invalid": {
        "en": "Your alias must be 3 to 24 characters: letters, numbers, spaces, dots or hyphens.",
        "es": "El alias debe tener de 3 a 24 caracteres: letras, números, espacios, puntos o guiones.",
    },
    "too_many_signups": {
        "en": "Too many sign-ups from this connection. Try again in an hour.",
        "es": "Demasiados registros desde esta conexión. Intenta en una hora.",
    },
    "alias_taken": {
        "en": "That alias is taken. Try another one.",
        "es": "Ese alias ya está en uso. Prueba con otro.",
    },
    "review_locked": {
        "en": "Solve this challenge first to see its explanation.",
        "es": "Resuelve este reto primero para ver su explicación.",
    },
    "bad_kind": {
        "en": "Unknown leaderboard type.",
        "es": "Tipo de clasificación desconocido.",
    },
    # Teams
    "team_name_invalid": {
        "en": "Team names must be 3 to 30 characters: letters, numbers, spaces, dots or hyphens.",
        "es": "El nombre del equipo debe tener de 3 a 30 caracteres: letras, números, espacios, puntos o guiones.",
    },
    "team_name_taken": {
        "en": "A team with that name already exists.",
        "es": "Ya existe un equipo con ese nombre.",
    },
    "team_code_invalid": {
        "en": "No team has that code. Check it with your teammates.",
        "es": "Ningún equipo tiene ese código. Verifícalo con tu equipo.",
    },
    "team_full": {
        "en": "That team is full ({max} members).",
        "es": "Ese equipo está lleno ({max} integrantes).",
    },
    "already_in_team": {
        "en": "You're already on a team. Leave it first.",
        "es": "Ya estás en un equipo. Sal de él primero.",
    },
    "not_in_team": {
        "en": "You're not on a team.",
        "es": "No estás en ningún equipo.",
    },
    # Classes
    "class_name_invalid": {
        "en": "Class names must be 3 to 40 characters.",
        "es": "El nombre de la clase debe tener de 3 a 40 caracteres.",
    },
    "class_code_invalid": {
        "en": "No class has that code. Ask whoever created the class for it.",
        "es": "Ninguna clase tiene ese código. Pídeselo a quien creó la clase.",
    },
    "class_not_found": {
        "en": "You're not part of that class.",
        "es": "No haces parte de esa clase.",
    },
    "too_many_actions": {
        "en": "Too many team or class changes. Try again in an hour.",
        "es": "Demasiados cambios de equipo o clase. Intenta en una hora.",
    },
    # Admin
    "admin_denied": {
        "en": "Invalid admin token.",
        "es": "Token de administrador inválido.",
    },
    "no_alias": {
        "en": "No player has that alias.",
        "es": "No existe ese alias.",
    },
}


def pick_lang(query_lang: str | None, accept_language: str | None) -> str:
    for candidate in (query_lang, accept_language):
        if candidate:
            code = candidate.split(",")[0].split(";")[0].strip()[:2].lower()
            if code in LANGS:
                return code
    return DEFAULT_LANG


def t(code: str, lang: str, **params) -> str:
    entry = MESSAGES[code]
    return entry.get(lang, entry[DEFAULT_LANG]).format(**params)
