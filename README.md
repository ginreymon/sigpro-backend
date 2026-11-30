# SIGPRO Backend

## Required setup steps

### Create the OTP cache table (one-time, per database)

The OTP cache uses Django's database cache backend (`config/settings.py`, `CACHES`, location `django_cache_otp`). The table must exist before anyone can log in; otherwise login fails because the table is missing.

Run once from `backend/` with the virtualenv activated:

```
python manage.py createcachetable django_cache_otp
```

- Run it on every new environment (local, test, production) and on any freshly restored or recreated database.
- It is safe to re-run: if the table already exists, Django skips it.
