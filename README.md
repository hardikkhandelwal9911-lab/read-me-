# Gold (XAUUSD) Macro Dashboard

A one-screen view of what the wider economy is doing to gold. It runs on your own
computer, shows delayed free data, and **cannot place trades**. The score is an
untested rule of thumb, not advice.

## 1. Set up (once)

You need **Python 3.11 or newer** and **Git**.

**Windows** (open PowerShell; run one line at a time):

```powershell
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
```

Close PowerShell, open it again, then:

```powershell
git clone -b claude/fervent-keller-ro02uw https://github.com/hardikkhandelwal9911-lab/read-me-.git gold-dashboard
cd gold-dashboard
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**Mac** (needs [Homebrew](https://brew.sh); open Terminal):

```bash
brew install python@3.12 git
git clone -b claude/fervent-keller-ro02uw https://github.com/hardikkhandelwal9911-lab/read-me-.git gold-dashboard
cd gold-dashboard
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 2. Add your FRED key

1. Create a free account at <https://fred.stlouisfed.org>, then request a key under
   **My Account → API Keys**.
2. In the `gold-dashboard` folder, make a copy of `.env.example` named `.env`
   (the first `python run.py` also does this for you).

   Windows: `copy .env.example .env` then `notepad .env`
   Mac: `cp .env.example .env` then `open -e .env`
3. Paste the key right after `FRED_API_KEY=`, save, and close.

Never share the `.env` file. Git is told to ignore it.

## 3. Start and stop

```bash
python run.py
```

(On a Mac type `python3 run.py`.) Open <http://127.0.0.1:8000> in your browser.
The first load takes a minute or two, because it downloads history.

To stop, click the terminal window and press **Ctrl+C**.

To test every data source without opening the screen:

```bash
python run.py --check
```

If port 8000 is busy: `python run.py --port 8001`.

## 4. Reading the screen

| Part | What it tells you |
|---|---|
| Verdict | Five factors, each +1, 0 or -1 for gold. +3 or more = Buy bias, -3 or less = Sell bias, otherwise Stand aside. **INCOMPLETE** = a factor has no fresh data. **WAIT** = a high-impact US event is under 2 hours away. |
| Green / red | Good or bad **for gold**, not "price up" or "price down". Arrows show the price direction. |
| Grey + STALE | The number is older than its limit. Do not rely on it. |
| ⓘ | Tap or hover for a plain explanation. |
| Trend or range | ADX above 25 = trending, below 20 = ranging, between = unclear. |
| Correlations | Gold usually moves against the dollar and real yields (negative numbers). A "sign flip" warning means that link is unreliable for now. |

The five factors:

1. 10-year real yield, 5-day change: down more than 5 bp = +1, up more than 5 bp = -1.
2. US 2-year yield, same rule. (1 bp = 0.01%.)
3. Dollar index, 5-day change: down more than 0.5% = +1, up more than 0.5% = -1.
4. Your data surprise entry: Soft = +1, In line = 0, Hot = -1. **Expires after 5 days.**
5. Flows: -1 if gold speculator positioning is above the 90th percentile or the GLD
   fund is down more than 3% in 20 days; +1 if positioning is below the 70th
   percentile and GLD is up; otherwise 0.

All these numbers are in `config.yaml`. Change them there, then restart.

## 5. Weekly update routine (about 10 minutes)

In **Manual inputs** at the bottom of the screen:

1. FedWatch hike / hold / cut chances (CME FedWatch page).
2. ECB and Bank of Japan expectations.
3. PMI new orders and prices paid.
4. Central bank gold buying and GLD tonnes held.
5. Your weekly note.

Also enter the **data surprise** after each major US release (CPI, payrolls, PCE).
Because it expires after 5 days, a once-a-week habit leaves the verdict marked
INCOMPLETE on some days. To allow 7 days, change `surprise_expires_days` in
`config.yaml`. Entries older than 7 days are flagged OLD.

## 6. Data sources and their delays

| Source | What | Asked every | How old the data normally is |
|---|---|---|---|
| Yahoo Finance | Prices | 2 minutes | About 10–15 minutes. Gold is **futures**, not spot. |
| FRED | US yields and economic data | 1 hour | Yields 1–2 business days; monthly data 1–2 months |
| Bundesbank | German 2y, 10y | 6 hours | Same or previous day. Fitted curve, not a traded quote. |
| Japan MOF | Japan 10y | 6 hours | A few days |
| Bank of England | UK 2y | 12 hours | Can lag one to two weeks; shows STALE when it does |
| CFTC | Positioning | 6 hours | Tuesday's figures, published Friday |
| ForexFactory export | Calendar, this week only | 1 hour | No "actual" results in this free feed |
| Fed, ECB, BoJ, investingLive | Headlines | 5 minutes | Minutes |

Known limits:

- **USD/CNH**: Yahoo gives no history, so changes appear only after the app has
  recorded enough days.
- **MOVE**: Yahoo lists the `^MOVE` ticker under a different name. The screen says
  UNVERIFIED; check it against another source before using it.
- **FXStreet** news is not included because the site refuses automated requests.
- The History chart only has days on which the app was running.

## 7. What each file does

| File | Job |
|---|---|
| `run.py` | Starts the app |
| `config.yaml` | Your settings, thresholds and holiday lists |
| `.env` | Your secret key (only on your computer) |
| `requirements.txt` | The Python packages used |
| `app/config.py` | Reads settings and hides the key from logs |
| `app/db.py` | Saves data in `data/dashboard.db` |
| `app/scheduler.py` | Decides when to fetch |
| `app/fetchers/` | One file per data source |
| `app/timeutil.py` | India time, sessions, market hours, STALE rules |
| `app/analytics.py` | Calculations: changes, correlations, ADX, spreads |
| `app/scoring.py` | The five-factor score |
| `app/metrics.py`, `app/panels.py`, `app/analysis_panels.py` | Build each panel |
| `app/manual.py` | Your typed inputs |
| `app/api.py` | The local web server |
| `static/` | The screen (HTML, style, script, Chart.js) |
| `tests/` | Automatic checks. Windows: `.venv\Scripts\python -m pytest`. Mac: `.venv/bin/python -m pytest` |

## 8. Common problems

| You see | Fix |
|---|---|
| `python` is not recognised | Reinstall Python, then open a new terminal. On Windows try `py run.py`. |
| "A package is missing" | Run the `pip install -r requirements.txt` line from Setup again. |
| "No FRED key yet" | Check `.env` is in the project folder and has the key after `=`, then restart. |
| FRED says HTTP 400 | The key is wrong or has a space. Paste it again. |
| Calendar says HTTP 429 | It was asked too often. Wait; it retries by itself. |
| A card says STALE | Normal for slow sources or after holidays. Click "Data health" for errors. |
| "Cannot reach the app" | The terminal running `python run.py` was closed. Start it again. |
| Anything else | Look at `logs/app.log`. |

To get a newer version later:

```bash
git pull
```

Your `.env` file and saved data stay as they are.

## 9. Using it on your phone

The screen is laid out for phones, but the app only listens to the computer it runs
on. That keeps it private, so a phone cannot open it over Wi-Fi.
