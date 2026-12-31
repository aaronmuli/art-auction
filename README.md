# Art Auction

## Set up Supabase (once)
1. Create a project at https://supabase.com.
2. Open SQL Editor, paste all of `schema.sql` and run it. This creates the tables, functions and image bucket.
3. Copy `.env.example` to `.env` and fill in the project URL, the secret key (Project Settings, API Keys;
   `sb_secret_...`) and your own admin password.

Never put the secret key in browser code or commit `.env`.

## Run it
    pip install -r requirements.txt
    python seed.py                       # optional sample artworks
    uvicorn app:app --reload

- Auction: http://localhost:8000
- Add artworks and see winners: http://localhost:8000/admin

## Put it online
- Start command: `uvicorn app:app --host 0.0.0.0 --port $PORT`
- Set the three variables from `.env` in your host's settings.
- Use HTTPS. No persistent disk is needed.

## How bidding works
- Each bid must beat the current one by at least the minimum raise.
- A bid in the last 2 minutes resets the timer to 2 minutes.
- Winners pay you directly; contact them from the admin page.

## Before real money is involved
Email addresses are not verified, so anyone can place a fake bid. Add email link verification and rate limiting.
