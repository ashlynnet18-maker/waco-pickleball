# Waco Pickleball

A responsive Django web app based on Rachel's client meeting at Waco Regional Tennis Center. The organizer controls the roster, games, court allocation, and dates for each skill level and division. Players submit final scores for their own games. Spectators enter a separate code to follow results.

## Run locally on your Mac

Unzip the project, open the `waco_pickleball` folder in VS Code, and run these commands in the terminal. Use Python 3.10 or later.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py demo_league
python manage.py runserver
```

Open http://127.0.0.1:8000/. Click **Organizer** and sign in with the username and password from `createsuperuser`. The demo command prints the player code, spectator code, and roster PINs. It creates four dated sessions with four fixed teams playing four games each session. That’s 16 games per team and 32 court matches overall. The first session uses today's date to make player scoring available during your demo. Run the demo command once per fresh database to use today's date.

## Create Rachel’s league

1. Open **Organizer → New division**. Enter the event name, skill level, and division format. Set the roster size to the number of doubles teams or individual scramble players. The organizer supplies any eligibility rules for the chosen doubles format when entering teams.
2. Enter the roster. For fixed doubles, enter a player and a partner on each row. For scramble, enter one player per row and leave the partner blank.
3. Add one session for each date. Set the start and end times, minutes per game, first court number, number of courts, and game target. For fixed doubles, the target is **games per team for that session**. For scramble, it is **total doubles matches in that session**. Times are in Waco local time. Location is optional. Use consistent location text across divisions that share the same physical courts.
4. To run playoffs, choose the number of qualifiers and add a later session flagged **Reserve this session for playoffs**. The match count for playoffs comes from the bracket or partner rotation. Enter any positive value in the session’s Games field for that reservation.
5. Save. Go back to **Organizer**, open the division, and click **Generate schedule**. Review the sessions, rounds, court numbers, and times before sharing codes. You can clear an unscored schedule to edit the setup.
6. Share the division's **player code** with players and each **roster PIN** privately with its team or player. Share the **spectator code** with viewers. Codes accept uppercase and lowercase and omit visually confusing characters.
7. Players enter a finished result starting at the scheduled game time until midnight in Waco. The first score is recorded immediately. Organizers can correct scores outside that window. Spectators see final results when they refresh.
8. When all regular scores are in, click **Schedule next playoff round**. Fixed doubles use single elimination with top-seed byes for six teams. Repeat after entering the results for each round. Scramble finals start a fresh round robin with new partners, scored separately. Four, six, or eight players can advance in a scramble because doubles needs at least four.
9. To add co-organizers, sign in as the superuser, open **Admin → Users**, add their account, enable **Staff status**, and assign the **Pickleball Organizers** group. The demo command creates the group. Only grant staff status to organizers, since all staff accounts can manage schedules and scores.

## Scheduling and scoring decisions

- Fixed teams stay together. One cycle covers every opponent in the division. Additional games repeat the cycle, so Rachel can exceed the default length of a round robin. An odd team count requires an even per-team target in each session.
- Scramble prioritizes unused partnerships and tries to distribute games evenly. It requires every pair to partner at least once across the regular schedule. It can use repeated partnerships when a roster or target calls for extras. Scramble game totals per player may differ.
- The default leaderboard sorts by wins, fewer losses, points scored, then point differential (points scored minus points allowed). A division can rank by total points first. Exact ties display the same rank. When a tie affects bracket seeding, earlier roster entry is the deterministic tiebreaker.
- Games default to 11 points with a one-point margin, with an organizer setting for win-by-two. Score edits that would affect a generated later round require clearing unscored playoffs first. Once dependent playoff scores exist, corrections would need a dedicated organizer workflow.
- Roster and score data are stored in SQLite. The setup above uses Django's local development server. For a phone demo on the same trusted network, start it with `DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,YOUR_MAC_LAN_IP python manage.py runserver 0.0.0.0:8000`, then open `http://YOUR_MAC_LAN_IP:8000/` on your phone. This project has no hosted deployment.

## Where the code lives

- `leagues/models.py` defines divisions, roster entries, sessions, and games.
- `leagues/scheduling.py` generates matchups, assigns courts, and calculates standings and playoff rounds.
- `leagues/views.py` handles code access, organizer actions, and scores.
- `templates/` and `static/courts.css` define the browser interface.
