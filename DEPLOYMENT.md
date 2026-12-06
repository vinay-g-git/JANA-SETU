# Deploying the JANASETU prototype

This guide prepares a **fictional-data demo**, not an official government service. Department assignments are internal labels; the app does not dispatch reports to authorities. Do not invite the public to submit real personal information until a separate production security, privacy and operational review has been completed.

The deployment uses Netlify for the static browser client, Render for the FastAPI server, and Supabase for authentication, the database and private photo storage. Creating accounts or publishing services has not been performed by this guide.

## Before publishing

1. Review the local changes, commit them, and push the intended branch to GitHub. Hosting providers can only build the version they receive. Never commit `.env`, service-role keys, Groq keys, or SMTP credentials.
2. Decide whether the demo should use a separate Supabase project. The existing connected project can contain existing reports; reusing it exposes the demo to that data and vice versa. Do not run the initial schema again on an existing database. For a new project, follow the ordered migration and private `report-photos` bucket instructions in README.md; apply the two timestamped migrations once as well. Confirm migrations and storage settings on whichever project is selected.
3. Prepare one citizen and one administrator test account. Grant the admin role only to the intended account using the SQL in README.md. Access must be enforced server-side, not merely by hiding the admin interface.
4. For sign-in emails to addresses outside the Supabase organization, configure a custom SMTP provider in Supabase Auth and review its email rate limits. The built-in provider is restricted to organization team addresses and has a low rate limit. Never store SMTP credentials in the frontend or repository.

## Configure the API on Render

Create a web service from the repository using `render.yaml` as a Blueprint, or use its build command, start command and health check when configuring a service manually. Set these values in Render's environment settings:

| Variable | Value |
| --- | --- |
| `SUPABASE_URL` | Selected Supabase project URL. |
| `SUPABASE_ANON_KEY` | Its publishable key or legacy anon key. |
| `SUPABASE_SERVICE_ROLE_KEY` | Its secret/service-role key, **server only**. |
| `CORS_ORIGINS` | Exact HTTPS origin of the Netlify site, without a trailing slash; multiple origins may be comma-separated. |
| `GROQ_API_KEY` and `GROQ_MODEL` | Optional, server only; omit both to use fallback classification. |

If the final Netlify address is not yet known, set an HTTPS placeholder and update `CORS_ORIGINS` when the address is available. Render must restart/redeploy with the updated value. Check `https://YOUR-API.onrender.com/api/v1/health`; it is a process health check, not proof that database, email or classification are working. Render free services may sleep and can take time to start.

## Configure the frontend on Netlify

Connect the same GitHub repository and branch. `netlify.toml` builds the site into `dist/`. Set these **build-time** environment variables in Netlify before building:

| Variable | Value |
| --- | --- |
| `PUBLIC_SUPABASE_URL` | The same selected Supabase project URL. |
| `PUBLIC_SUPABASE_PUBLISHABLE_KEY` | That project's publishable key or legacy anon key; it will be public in the browser. |
| `PUBLIC_API_BASE_URL` | Render API URL ending in `/api/v1`, such as `https://YOUR-API.onrender.com/api/v1`. |

The build rejects secret/service-role keys in the public-key field and excludes hidden files, including `.env` files. This validation is a safeguard, not a substitute for reviewing what is published. Never add `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, or SMTP credentials to Netlify. Update `CORS_ORIGINS` on Render to the resulting Netlify HTTPS origin and restart the API.

In Supabase Auth URL configuration, set the site URL and add the exact redirect URLs `https://YOUR-SITE.netlify.app/?view=report`, `https://YOUR-SITE.netlify.app/?view=track`, and `https://YOUR-SITE.netlify.app/?view=admin`. Include a custom domain if used. Keep the local redirect URLs if local development still uses this project. Test actual email links; redirect allow-list configuration and email delivery must both work.

## Verify the hosted demo

- Confirm the frontend loads over HTTPS and the API health endpoint responds. Check browser console and network errors.
- Sign in as a citizen, submit a fictional report and photo, reload, and open the report in tracking. Sign-in emails must reach the chosen account.
- Sign in as an admin. Confirm the admin dashboard and Bengaluru map load; group a suitable fictional report, assign an internal department and change its status.
- Return to the citizen account and verify the status and in-app notification after refresh. Notifications are in-app only; no email, SMS or external dispatch is implemented.
- With a citizen account and while signed out, check that admin API requests are denied and that private photos cannot be read directly. Review Supabase security advisors, RLS and storage policies for the chosen project.
- Test on a phone, including sign-in, upload and browser back navigation. Confirm the prototype disclaimer is visible.

The current public-endpoint limiter is per-process and uses the direct peer address. Behind a hosting proxy it may group multiple users and cannot provide reliable distributed protection. Add and test a trusted gateway or shared rate limiter before public use. Matching and dashboard counts also have documented scan limits; see README.md. Backups, monitoring, abuse handling, retention and a privacy policy need a production plan before collecting real reports.

References: [Render FastAPI](https://render.com/docs/deploy-fastapi), [Netlify build variables](https://docs.netlify.com/build/configure-builds/environment-variables/), [Supabase redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls), [Supabase custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp).
