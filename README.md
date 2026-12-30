# UTM Moodle Bot

English | [简体中文](README.zh-CN.md)

**[Set it up in 5 steps](#set-up)** · [Set it up with AI](#quick-setup-with-ai) · [What it tells you](#what-it-tells-you) · [Commands](#in-telegram)

Sends you a Telegram message when something changes on UTM e-learning. It runs on your own computer, needs only Python 3.9 or newer, and never submits or posts anything to Moodle.

Unofficial: not affiliated with or endorsed by Universiti Teknologi Malaysia.

`/due` looks like this (made-up courses):

> 📋 **Unfinished work** (3)
>
> 🔴 **Today, Mon 4 Jan**<br>
> • Assignment 2<br>
> &nbsp;&nbsp;&nbsp;midnight tonight, **7h left** · Advanced Calculus
>
> 🟡 **Fri 8 Jan** (in 4 days)<br>
> • Lab report 3<br>
> &nbsp;&nbsp;&nbsp;11:59 PM · Physics
>
> 🟢 **Thu 14 Jan** (in 10 days)<br>
> • Research proposal<br>
> &nbsp;&nbsp;&nbsp;5:00 PM · Science and Society

## Set up

It takes about 10 minutes. You need a computer you use often, Telegram on your phone, and your UTM e-learning login. You do not need to know how to code.

### Quick setup with AI

If you have an AI tool that can run commands on your computer, such as Claude Code, Codex or Gemini CLI, paste this into it. A chat website alone cannot install the bot, but it can guide you through the manual steps below.

```text
Help me set up this bot on my computer: https://github.com/OwenAw/utm-moodle-bot

1. Read the README first, then check that Python 3.9 or newer is installed. Ask me before installing anything.
2. Download the project into a permanent folder called utm-moodle-bot in my Documents. If that folder already exists, ask me first, and never delete or overwrite its "data" folder.
3. Tell me how to create my own bot with @BotFather in Telegram, and wait until I say I have the token.
4. Open the setup in a NEW terminal window that I can type in: setup.bat on Windows, or "sh setup.sh" on macOS and Linux. Explain each question it will ask. I will answer them myself.
5. When I say it is finished, run "python moodle_bot.py status" and tell me whether it works.

Never ask me for my Telegram token or UTM password, and never read, print or upload anything in the "data" folder. I will type them only in the setup window.
```

**Never paste your token or UTM password into the AI chat**, even if it asks. Type them only in the setup window.

### 1. Install Python

Get version 3.9 or newer from [python.org](https://www.python.org/downloads/).

- **Windows:** if the installer shows "Add python.exe to PATH", tick it.
- **macOS:** after installing, open the new Python folder in Applications and double-click `Install Certificates.command`.

### 2. Download the bot

1. On this page, click the green **Code** button, then **Download ZIP**.
2. Extract the ZIP. Do not run the bot from inside it.
3. Move the extracted folder somewhere permanent, such as Documents. Automatic scans remember this location.

### 3. Create your Telegram bot

Everyone needs their own bot. Do not use a friend's.

1. In Telegram, open [@BotFather](https://t.me/BotFather) (the one with the blue tick) and send `/newbot`.
2. Choose any name, such as `My UTM Bot`.
3. Choose a username that ends in `bot` and is not taken, such as `aminah_utm_bot`.
4. BotFather replies with a **token**, a long code like `1234567890:AAE...`. Copy it. It works like a password, so do not share it or post a screenshot of it.

### 4. Run the setup

- **Windows:** double-click `setup.bat`. If Windows warns that it protected your PC, click **More info → Run anyway**, but only if you downloaded the bot from this page.
- **macOS or Linux:** open a terminal in the folder and run `sh setup.sh`. Linux needs systemd.

A window asks you these questions:

| It asks for | What to do |
|---|---|
| Bot token | Paste the token and press Enter. **Nothing appears as you paste or type; this is normal.** |
| A message to your bot | Open the link it shows, press **Start** in Telegram, then type `y` if the name shown is yours. |
| UTM username and password | Use your e-learning login. The password also stays hidden. It is sent only to UTM and is not saved. |
| Hour for the daily summary | Press Enter for 8 AM, type another hour (0-23), or `n` for none. |
| Save all course files? | `y` downloads your notes, which can be several hundred MB. You can change this later. |
| Answer commands in Telegram? | `y` is recommended, so that `/due` and the others work. |

### 5. Check that it works

Within a few minutes, Telegram shows "✅ Watching ... courses" with your upcoming deadlines. Send `/due` to your bot to try it. The first scan does not report what was already on Moodle, only what changes from now on.

Scans run every 2 hours while your computer is on and you are signed in. Changes made while it was off are reported at the next scan.

### If something goes wrong

| Problem | Try this |
|---|---|
| "Python 3.9 or newer is needed" | Install Python (step 1), then run the setup again. |
| "No message arrived" | Run the setup again, and send your bot a message within 3 minutes. |
| "Login failed" | Check that the same username and password work on [elearning.utm.my](https://elearning.utm.my). |
| The bot does not answer | Wait a minute, check that your computer is on, then run `python moodle_bot.py listener on`. |
| `python` is not recognised | Use `py` instead on Windows, or `python3` on macOS and Linux. |
| You moved the folder | Run `python moodle_bot.py schedule` and `python moodle_bot.py listener on` in the new place. |

It is safe to run the setup again; finished steps are skipped. To type a command on Windows, open the bot's folder in File Explorer, click the address bar, type `cmd` and press Enter.

Still stuck? Open an [issue](https://github.com/OwenAw/utm-moodle-bot/issues) with the error message, but never include your token, your password or anything from the `data` folder.

**Update:** download the ZIP again and copy its files over the old ones. Keep your `data` folder. **Stop:** run `python moodle_bot.py unschedule`, then delete the folder.

Automatic running is used daily on Windows. On macOS and Linux only the automated tests have been run, so please report problems with the schedule there.

## What it tells you

- new or updated notes, activities, text notices and the text under section headings, with what the text says
- new assignments, changed deadlines, what changed in the instructions, and reminders 3 days and 1 day before, unless you have submitted
- new or edited posts in Announcements forums
- quizzes 3 days and 1 day away, unless you have finished one attempt, and changed quiz dates
- a daily summary of unfinished work, if you want one
- a new semester site, an expired login, repeated failed scans, or one part of Moodle (such as quizzes or one course) that stays unreadable

A quiz open for a day or less is counted from when it opens. A longer one is counted from when it closes.

## In Telegram

These work if you turned on the listener (`python moodle_bot.py listener on`).

| Send | To |
|---|---|
| `/due` | see unfinished work in the next 2 weeks |
| `/scan` | check Moodle now |
| `/find words` | search inside your saved course files (see below) |
| `/mute name` | stop reminders for an assignment, quiz or whole course |
| `/unmute name` | turn them back on |
| `/muted` | list what is muted |
| `/status` | see when Moodle was last checked and what could not be read |
| `/settings` | see your settings |
| `/videos on` or `off` | include or leave out videos in downloads |
| `/autodownload on` or `off` | save new files at every scan |
| `/folder` | see where files are saved |
| `/guide name` | how to do an assignment, how hard it is and how long it takes (PDF, see below) |
| `/draft name` | write a study draft for an assignment (PDF, see below) |

The bot answers only you. `/scan` runs in the background, so other commands keep working while it checks Moodle and saves files. A changed download setting applies from the next file. If a scan fails because of the network, the listener tries again after a few minutes. After you replace `moodle_bot.py` with a newer version, the listener restarts by itself within about 5 minutes and tells you in Telegram.

## On your computer

Run these as `python moodle_bot.py <command>` in this folder.

| Command | What it does |
|---|---|
| `due`, `scan`, `mute`, `unmute`, `muted` | same as in Telegram |
| `status` | show when Moodle was last checked and what could not be read |
| `list` | show everything the bot can see |
| `digest 8` | send the daily summary at 8:00; `digest off` stops it |
| `download` | save files you do not have; add `--dry-run` to see them first, `--course NAME` for one course, or `--videos off` to leave out videos |
| `download --folder PATH` | choose where files go (default: `UTM Notes` in your home folder) |
| `savefolder PATH` | the same, without downloading; not possible from Telegram, because `/get_12` can send files from there |
| `folder COURSE PATH` | use your own folder for a course; new files go into its `Moodle` subfolder |
| `autodownload on` | save new files at every scan, and say in Telegram where they went |
| `calendar` | get a private link that Google Calendar can subscribe to |
| `schedule --hours 4` | change how often it scans (default: 2) |
| `unschedule` | stop everything automatic |
| `login` | log in again, for a new semester or an expired login |

Files are saved as semester, course, section. If you move a course folder out of the semester folder, but keep its name and leave it in the download folder or one folder below, new files follow it there. Downloads never overwrite a file. An updated file is saved separately, with its date in the name. In a folder you linked, files you already have are skipped, even if you renamed them.

## Guides and study drafts (optional)

Everything else works without this part, and the two commands are hidden if Claude Code is not installed. Both use Claude, arrive in Telegram as a PDF, and never submit anything. The PDF and its LaTeX source are also saved in the course's `AI Drafts` folder.

- `/guide Assignment 2` helps you do it yourself: difficulty, estimated hours, what to revise, the steps, common mistakes and a plan until the deadline. It does not give the answers.
- `/draft Assignment 2` writes a first version: how it read the questions, then worked steps, an outline or code, then what to check.

On your computer, use `python moodle_bot.py guide Assignment 2` or `draft Assignment 2`.

- Add what only you know after a `|`, for example `/draft Group Assignment 1 | we are group 1`. You can also ask for a language this way, such as `| in Chinese`. On your computer, use `--note "we are group 1"`.
- It needs [Claude Code](https://claude.com/claude-code), installed and logged in, and uses your own Claude account. The assignment and up to 150 course files are made available to Claude, so what it reads is sent to Anthropic.
- Claude can only read a temporary copy of those files. It cannot run commands, browse the web or change your files.
- For PDFs over 10 pages it also needs [poppler](https://poppler.freedesktop.org) (`pdftoppm`). MiKTeX includes a suitable copy; TeX Live's does not work. The bot picks the right one if you have both.
- The PDF needs LaTeX (`xelatex`), from [TeX Live](https://tug.org/texlive/) or [MiKTeX](https://miktex.org). Without it you get the LaTeX source. If the LaTeX has errors, Claude gets two tries to repair it.
- Drafts and guides can be wrong, and the difficulty and hours are estimates. Check each step.
- **Follow UTM's and your lecturer's rules on AI.** Handing in AI-written work as your own can be academic misconduct. Write the final version yourself.

## Searching your files

`/find residue theorem` lists the saved files and pages with that phrase, or with all of the words, and a line of text around it. Tap `/get_12` next to a file to have it sent to your phone (up to 50 MB). On your computer, use `python moodle_bot.py find residue theorem`.

- It searches your download folder and the folders you linked, in PDF, Word, PowerPoint and text files. No AI is used, and only the answer and the files you ask for go through Telegram.
- The bot's own folder, which holds your tokens, is never searched or sent.
- PDFs need one extra program: `pdftotext`, which comes with TeX Live, MiKTeX and [poppler](https://poppler.freedesktop.org), or the Python package from `python -m pip install pypdf`.
- The first search reads every file and can take a few minutes. After that, only new and changed files are read.
- Scanned pages have no text to search, and formulas are often stored in a way that cannot be found. Old `.doc` and `.ppt` files, and files of other types, are found by name only.

## New semester

UTM uses a new site each semester. The bot checks daily and messages you when it appears; run `login` then. The old semester is checked for 4 more weeks.

## Limits

- Posts in ordinary discussion forums are not reported, because most are from students. A new forum is, with its description.
- Items hidden or locked by the lecturer are reported when they open to you.
- Google Calendar refreshes subscribed calendars on its own schedule, often once or twice a day.

## Private files

`data/` holds your Telegram token, Moodle token and scan history. Anyone with these tokens can use your bot or read your Moodle account, so never share or upload that folder, or paste its contents into a GitHub issue. If a token leaks, send `/revoke` to @BotFather for Telegram, and change your UTM password and ask UTM's e-learning support how to reset the Moodle token. It also holds the text of your course files if you use `/find`. Errors are written to `data/bot.log`, `data/listener.log`, `data/draft.log` and `data/find.log`.

## Tests

```sh
python test_moodle_bot.py
```

They use a fake Moodle and a fake Telegram on your own computer. No account is needed.

## Credits

[utm-moodle-watch](https://github.com/dingzy53/utm-moodle-watch) by dingzy53 is a similar project with more features for Linux and AI agents. It inspired the announcement alerts and quiz reminders here. No code was copied from it.

## Licence

[MIT](LICENSE)
