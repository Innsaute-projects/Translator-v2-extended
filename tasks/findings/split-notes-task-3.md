# Split notes, task 3 (commands, app)

- commands/helpers.py:_NO_ACCESS: missing space before the string (`_NO_ACCESS ="..."`); cosmetic only.
- commands/admin.py:config_command: `setattr(cfg, ...)` changes the value on `cfg` only; modules that imported a constant by value (e.g. MASTER_PASSWORD, ENV_FILE) keep their copy. Same as the original; relevant to cleanup of config handling.
- commands/admin.py:password_command: `bot.password_cooldowns` records the attempt time before the password is checked, so a correct password after a wrong one inside the cooldown is refused (original behaviour).
- No closure is shared across command groups: pyflakes reports no undefined names in any group file.
