# Hosting the Dash app on Render

The Streamlit app on Streamlit Community Cloud is not touched by any of this. Render reads
`render.yaml` and `requirements-dash.txt`; Streamlit reads `requirements.txt`.

We have not checked Render's current free-plan limits for this write-up. Read them on the
pricing page before relying on them (at the time of writing, a free web service sleeps after
about 15 minutes without a visit and wakes in under a minute).

## One-time setup (Gustavo, about 10 minutes)

1. **Rotate the database password first.** Supabase > Project Settings > Database > Reset
   database password. Then update your local `.streamlit/secrets.toml` with the new one.
   (The old password was shown in an earlier session; do not paste the new one anywhere but
   Supabase, your local file and Render.)
2. **Create a Render account** (render.com, "Sign up with GitHub" is simplest) and allow it to
   read the repository `menu_to_movement_app`.
3. **New > Blueprint**, pick the repository and the branch `dash-port`. Render reads
   `render.yaml` and shows one web service, `menu-to-movement`.
4. **Fill the three private values** when it asks (Environment):
   - `DB_HOST`: Supabase > Connect > Session pooler > host (looks like `aws-...pooler.supabase.com`)
   - `DB_USER`: the pooler user, `postgres.<project ref>`
   - `DB_PASSWORD`: the new password
   Port (5432) and database name (`postgres`) are already in the file. Five separate fields:
   never paste a whole connection string, the app refuses it on purpose.
5. **Deploy.** The first build takes a few minutes. The address is shown at the top of the
   service page, usually `https://menu-to-movement.onrender.com`.

## Check it

Open the address. It should open on McDonald's Big Mac, 49 / 62 / 66 / 132 minutes at 70 kg.
The Data quality tab should say 35,816 meals and 10,153 rejected rows.

If a tab shows a yellow message instead, it says what is wrong: wrong password, database
paused, or settings missing. Supabase's free plan pauses a project after a week idle: restore
it in the Supabase dashboard.

## Before the video and before grading

- Open the page once a minute or two before recording, so the free service is awake.
- Do not change the branch while recording.

## After `dash-port` is merged

In Render, service Settings > Branch: change `dash-port` to `main` (and in `render.yaml`,
the `branch:` line). If the Dash app becomes the final URL, say so in `README.md`.
