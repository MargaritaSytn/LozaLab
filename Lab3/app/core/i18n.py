"""Localization of server messages (Ukrainian and English).

The locale of a request is negotiated from the ``Accept-Language`` header.
Messages are referenced by stable codes, so clients can rely on the code
and show the localized text to the user.
"""

from app.core.config import get_settings

MESSAGES: dict[str, dict[str, str]] = {
    "not_found": {"uk": "Об'єкт «{entity}» не знайдено", "en": "{entity} not found"},
    "validation_error": {"uk": "Некоректні вхідні дані", "en": "Invalid input data"},
    "internal_error": {"uk": "Внутрішня помилка сервера", "en": "Internal server error"},
    "database_error": {"uk": "Помилка роботи з базою даних", "en": "Database error"},
    "conflict": {
        "uk": "Запит суперечить наявним даним",
        "en": "The request conflicts with existing data",
    },
    "email_taken": {
        "uk": "Користувач з такою електронною адресою вже існує",
        "en": "A user with this email already exists",
    },
    "invalid_credentials": {
        "uk": "Неправильна електронна адреса або пароль",
        "en": "Incorrect email or password",
    },
    "wrong_password": {
        "uk": "Поточний пароль указано неправильно",
        "en": "The current password is incorrect",
    },
    "user_inactive": {"uk": "Обліковий запис заблоковано", "en": "The account is disabled"},
    "not_authenticated": {"uk": "Потрібна автентифікація", "en": "Authentication required"},
    "token_invalid": {"uk": "Недійсний або прострочений токен", "en": "Invalid or expired token"},
    "device_key_invalid": {"uk": "Недійсний ключ пристрою", "en": "Invalid device key"},
    "forbidden": {"uk": "Недостатньо прав для виконання дії", "en": "Insufficient permissions"},
    "consent_required": {
        "uk": "Потрібна згода на обробку персональних даних",
        "en": "Consent to personal data processing is required",
    },
    "already_member": {
        "uk": "Користувач уже є учасником господарства",
        "en": "The user is already a farm member",
    },
    "last_owner": {
        "uk": "Не можна видалити або понизити останнього власника господарства",
        "en": "The last farm owner cannot be removed or demoted",
    },
    "plot_other_farm": {
        "uk": "Ділянка належить іншому господарству",
        "en": "The plot belongs to another farm",
    },
    "node_other_farm": {
        "uk": "Вузол належить іншому господарству",
        "en": "The node belongs to another farm",
    },
    "task_other_farm": {
        "uk": "Завдання належить іншому господарству",
        "en": "The task belongs to another farm",
    },
    "batch_too_large": {
        "uk": "Пакет перевищує {max} записів",
        "en": "The batch exceeds {max} records",
    },
    "node_retired": {"uk": "Вузол виведено з експлуатації", "en": "The node is retired"},
    "invalid_transition": {
        "uk": "Перехід зі статусу «{src}» у «{dst}» не дозволено",
        "en": "Transition from '{src}' to '{dst}' is not allowed",
    },
    "result_required": {
        "uk": "Для закриття перевірки потрібно вказати результат",
        "en": "A result is required to close the inspection task",
    },
    "photo_type": {
        "uk": "Непідтримуваний тип файлу: {type}",
        "en": "Unsupported file type: {type}",
    },
    "photo_size": {"uk": "Розмір файлу перевищує {max} МБ", "en": "The file exceeds {max} MB"},
    "assignee_invalid": {
        "uk": "Виконавцем може бути лише учасник господарства з роллю оглядача або вищою",
        "en": "The assignee must be a farm member with the inspector role or higher",
    },
    "duplicate_task_in_route": {
        "uk": "Завдання повторюється в маршруті",
        "en": "A task appears twice in the route",
    },
    "task_title_auto": {
        "uk": "Перевірити ділянку {plot}: {rules}",
        "en": "Inspect plot {plot}: {rules}",
    },
    "notify_task_critical": {
        "uk": "Критичний пріоритет: {task} на ділянці {plot}, перевірити протягом 12 год",
        "en": "Critical priority: {task} on plot {plot}, inspect within 12 h",
    },
    "notify_task_high": {
        "uk": "Високий пріоритет: {task} на ділянці {plot}, перевірити протягом 24 год",
        "en": "High priority: {task} on plot {plot}, inspect within 24 h",
    },
    "notify_task_medium": {
        "uk": "Середній пріоритет: {task} на ділянці {plot}, перевірити протягом 72 год",
        "en": "Medium priority: {task} on plot {plot}, inspect within 72 h",
    },
    "notify_task_low": {
        "uk": "Низький пріоритет: {task} на ділянці {plot}, перевірити за можливості",
        "en": "Low priority: {task} on plot {plot}, inspect when convenient",
    },
    "route_not_planned": {
        "uk": "Змінювати порядок можна лише в запланованому обході",
        "en": "Only a planned route can be reordered",
    },
    "task_title_draft": {
        "uk": "Перевірити ділянку {plot} (запропоновано підсумком)",
        "en": "Inspect plot {plot} (proposed by a summary)",
    },
    "draft_reason": {
        "uk": "Активні події без завдання перевірки: {refs}",
        "en": "Active events without an inspection task: {refs}",
    },
    "summary_plot_events": {
        "uk": "Ділянка {plot}: {rules}; найвища серйозність {severity}",
        "en": "Plot {plot}: {rules}; highest severity {severity}",
    },
    "summary_metric_change": {
        "uk": "Ділянка {plot}: {metric} у середньому {value} {unit} ({change} {unit} порівняно з попереднім періодом)",
        "en": "Plot {plot}: average {metric} {value} {unit} ({change} {unit} against the previous period)",
    },
    "summary_metric_value": {
        "uk": "Ділянка {plot}: {metric} у середньому {value} {unit}",
        "en": "Plot {plot}: average {metric} {value} {unit}",
    },
    "summary_task_closed": {
        "uk": "Перевірку {task} на ділянці {plot} закрито: {result}",
        "en": "Inspection {task} on plot {plot} closed: {result}",
    },
    "summary_inspections": {
        "uk": "Оглядів за період: {count}",
        "en": "Inspections in the period: {count}",
    },
    "summary_quiet": {
        "uk": "За період незвичних умов не виявлено",
        "en": "No unusual conditions were detected in the period",
    },
    "metric_soil_moisture": {"uk": "вологість ґрунту", "en": "soil moisture"},
    "metric_air_temperature": {"uk": "температура повітря", "en": "air temperature"},
    "metric_air_humidity": {"uk": "вологість повітря", "en": "air humidity"},
    "metric_leaf_wetness": {"uk": "змочування листя", "en": "leaf wetness"},
    "result_confirmed": {"uk": "умови підтверджено", "en": "conditions confirmed"},
    "result_not_confirmed": {"uk": "умови не підтверджено", "en": "conditions not confirmed"},
    "result_node_fault": {"uk": "технічна несправність вузла", "en": "node technical fault"},
    "result_plot_inaccessible": {"uk": "ділянка недоступна", "en": "plot inaccessible"},
    "admin_required": {
        "uk": "Дія доступна лише адміністратору системи",
        "en": "Only a system administrator can do this",
    },
    "admin_self_change": {
        "uk": "Адміністратор не може заблокувати себе або зняти з себе права адміністратора",
        "en": "Administrators cannot block themselves or revoke their own rights",
    },
    "rule_template_invalid": {
        "uk": "Шаблон правила {rule} має невірні параметри: {field}",
        "en": "Rule template {rule} has invalid parameters: {field}",
    },
    "summary_limit_reached": {
        "uk": "Для господарства вже сформовано {limit} підсумків за останню добу",
        "en": "The farm has already requested {limit} summaries in the last 24 hours",
    },
    "backup_damaged": {
        "uk": "Файл резервної копії пошкоджено, відновлення скасовано",
        "en": "The backup file is damaged, the restore was cancelled",
    },
    "backup_incompatible": {
        "uk": "Резервна копія створена для іншої версії схеми бази даних ({revision})",
        "en": "The backup was made for another database schema version ({revision})",
    },
    "rule_params_invalid": {
        "uk": "Правило {rule} має невірні параметри: {field}",
        "en": "Rule {rule} has invalid parameters: {field}",
    },
    "import_unknown_plot": {
        "uk": "Правило посилається на ділянку {plot}, якої немає в господарстві",
        "en": "A rule refers to plot {plot}, which the farm does not have",
    },
    "account_last_owner": {
        "uk": "Спочатку призначте іншого власника або видаліть господарство: {farms}",
        "en": "First appoint another owner or delete the farm: {farms}",
    },
    "last_admin": {
        "uk": "Це єдиний адміністратор системи; спочатку призначте іншого",
        "en": "This is the only system administrator; appoint another one first",
    },
    "period_invalid": {
        "uk": "Початок періоду має бути раніше кінця, а період не довшим за {max_days} діб",
        "en": "The period must start before it ends and last at most {max_days} days",
    },
}

ENTITY_NAMES: dict[str, dict[str, str]] = {
    "user": {"uk": "Користувач", "en": "User"},
    "backup": {"uk": "Резервна копія", "en": "Backup"},
    "farm": {"uk": "Господарство", "en": "Farm"},
    "member": {"uk": "Учасник господарства", "en": "Farm member"},
    "plot": {"uk": "Ділянка", "en": "Plot"},
    "node": {"uk": "Сенсорний вузол", "en": "Sensor node"},
    "rule": {"uk": "Правило", "en": "Rule"},
    "event": {"uk": "Подія", "en": "Event"},
    "task": {"uk": "Завдання перевірки", "en": "Inspection task"},
    "inspection": {"uk": "Огляд", "en": "Inspection"},
    "photo": {"uk": "Фотографія", "en": "Photo"},
    "route": {"uk": "Обхід", "en": "Route"},
    "notification": {"uk": "Сповіщення", "en": "Notification"},
    "summary": {"uk": "Підсумок", "en": "Summary"},
}


def negotiate_locale(accept_language: str | None) -> str:
    """Pick the best supported locale from an ``Accept-Language`` header.

    The header is parsed with quality factors, e.g. ``en-US,en;q=0.9,uk;q=0.8``.
    """
    settings = get_settings()
    if not accept_language:
        return settings.default_locale
    candidates: list[tuple[float, str]] = []
    for part in accept_language.split(","):
        pieces = part.strip().split(";")
        tag = pieces[0].strip().lower()
        quality = 1.0
        for param in pieces[1:]:
            name, _, value = param.strip().partition("=")
            if name == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        primary = tag.split("-")[0]
        if primary in settings.supported_locales:
            candidates.append((quality, primary))
    if not candidates:
        return settings.default_locale
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


# Decimal separator of each locale: Ukrainian writes 12,5, English writes 12.5.
DECIMAL_SEPARATORS = {"uk": ",", "en": "."}
MINUS_SIGN = "−"  # typographic minus, distinct from a hyphen


def format_number(value: float, locale: str, digits: int = 1, signed: bool = False) -> str:
    """Format a number for text shown to the user according to the locale."""
    text = f"{abs(value):.{digits}f}".replace(".", DECIMAL_SEPARATORS.get(locale, "."))
    if value < 0 and round(abs(value), digits) != 0:
        return MINUS_SIGN + text
    return f"+{text}" if signed else text


def translate(code: str, locale: str, **params: object) -> str:
    """Return the localized message for ``code`` with parameters substituted."""
    template = MESSAGES.get(code, MESSAGES["internal_error"])
    text = template.get(locale) or template["en"]
    if "entity" in params:
        entity_key = str(params["entity"])
        params["entity"] = ENTITY_NAMES.get(entity_key, {}).get(locale, entity_key)
    try:
        return text.format(**params)
    except (KeyError, IndexError):
        return text
