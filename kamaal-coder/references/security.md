# Security checklist

- [ ] No secrets in code, logs, tests or git history; `.env` is ignored by git
- [ ] Every outside input is validated (type, size, allowed values)
- [ ] Database queries are parameterised; no shell commands built from user text
- [ ] Output is escaped for HTML; no `eval` on user data
- [ ] User-supplied file paths cannot leave their folder
- [ ] Passwords are hashed with bcrypt, scrypt or Argon2
- [ ] Each protected action checks login AND ownership on the server
- [ ] Network calls use HTTPS and timeouts
- [ ] Error messages shown to users do not expose internals
- [ ] Dependencies audited where a tool exists (`npm audit`, `pip-audit`); else say not audited

A secret that was already committed must be rotated, not only deleted.
