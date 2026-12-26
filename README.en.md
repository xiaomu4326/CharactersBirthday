<div align="center">

<img src="apk/assets/icon.png" width="170" alt="Character Birthday Countdown">

# Character Birthday Countdown

**角色生日倒计时**

Keep your favorite characters' birthdays in one small window — sorted by how soon they are, counted down to the second, switchable between Chinese / English / Japanese.

[中文](README.md) · **English**

**Windows desktop (Tkinter, zero third-party dependencies)** · **Android (Flet)**

</div>

---

## Features

| Feature | Description |
| --- | --- |
| Second-level countdown | The detail card refreshes `Nd HH:MM:SS` every second until the next birthday — no manual refresh |
| Next 5 birthdays | Cards are sorted from nearest to farthest by remaining days and scroll with the mouse wheel |
| Full selection | A read-only dropdown lists every character, ordered by upcoming birthday as well |
| Today's birthdays highlighted | At 0 days the badge turns warm `#D08770` and reads "Today"; 1 day reads "Tomorrow" |
| Automatic midnight rollover | After midnight the cards are rebuilt and the date and labels refreshed — no restart needed |
| Three languages | Settings → Language settings: pick 中文 / English / 日本語; applies immediately and refreshes all texts. **The choice is saved and kept after exit and relaunch**: the desktop build writes `%APPDATA%\CharactersBirthday\settings.json`, the APK writes the `app_language` key in device storage (missing, corrupt or unsupported values fall back to Chinese) |
| Leap-day fallback | February 29 falls back to February 28 in non-leap years |
| Fictional dates | In-setting birthdays like August 32 still count down, rolling over at midnight on September 1 |
| HiDPI support | Calls `SetProcessDpiAwareness(1)` on Windows so the UI stays crisp |
| Birthday reminder (APK only) | A system notification at **09:00** on the birthday; alarms are scheduled ahead through AlarmManager, so it fires even when the app is in the background or has been killed — two upcoming birthdays per character |
| Birthday calendar | Top-bar "Calendar" opens a monthly calendar (a dedicated Tk window on desktop, a full page on APK): Monday-to-Sunday columns with **equal-sized square date cells** (96×96 px on desktop; about 48dp on phones and capped at 72dp on tablets for APK), each showing the day number and the characters whose birthday falls on that date underneath; the date area scrolls vertically (scrollbar / mouse wheel) while the **weekday header stays pinned at the top**; Previous/Next month and This month; today and birthday dates are highlighted; only real calendar dates are shown — fictional dates such as August 32 are omitted and February 29 appears only in leap-year February |
| Settings page | The "Settings" button in the top-right opens three groups: "Character settings" (add / edit / manage favorites / delete), "Language settings", "Developer mode" and "About" |
| Full pages (APK only) | Every settings page (menu / character settings / language settings / add / delete / about) is a **full page** (back arrow in the app bar, Android back walks the stack), no longer floating dialogs over the main screen |
| About page | App icon, short description, version number, license summary (code MIT · data CC0 1.0), a collapsible **full MIT License** (collapsed by default; click "▶ Show full MIT License" to expand a read-only scrollable view and "▼ Hide full MIT License" to collapse), an **AI-generated note (model: DeepSeek Flash / deepseek-flash)** and a link to the GitHub repository (opens in the browser on click) |
| Add characters in-app | Settings → Character settings → "Add character": fill in key / name / birthday; the desktop build writes back to `%APPDATA%\CharactersBirthday\` while the APK stores it on the device |
| Edit character info | Settings → Character settings → "Edit character": search and pick a character, then change key / name / birthday (changing the key renames it); the desktop build rewrites the files under `%APPDATA%\CharactersBirthday\`, the APK keeps the edit in device storage |
| Delete characters in-app (multi-select) | Settings → Character settings → "Delete character": search and tick one or more characters in the checkbox list (nothing preselected; selections survive search filtering; "Select all" selects the current filtered results and "Clear selection" clears everything; a summary shows the count and a name preview), then click Delete to confirm the batch; desktop removes them from `%APPDATA%\CharactersBirthday\` and rolls back on write failure, while the APK records tombstones so they stay hidden after a restart and cancels their scheduled reminders |
| Character search in settings | Edit character and Add favorite use **single-select search boxes**: type a key or display name to filter instantly (case-, width- and diacritic-insensitive), then click a result or press Enter to select it. The box clears and shows "Selected: name · key"; unmatched queries show "No matching characters". Desktop lists up to 5 results with a scrollbar; the APK shows a count line and, when there are more than 5 matches, a fixed ~5-row results area that scrolls internally; 5 or fewer matches use natural height. **Delete character** now uses a searchable **multi-select checkbox list**: nothing is preselected, several characters can be ticked, selections survive search filtering, and a summary shows the selected count and a name preview (desktop supports Ctrl/Shift multi-select; APK also offers Select all for the current filtered results and Clear selection) |
| Restore initial settings | The red "Restore initial settings" button at the bottom of the Settings menu: after confirmation it removes added characters, clears favorites, reverts edits and restores deleted default characters, turns developer mode off and returns to real time; **the language setting is kept unchanged**. Desktop overwrites the character JSON files under `%APPDATA%\CharactersBirthday` from the built-in defaults in `app/defaultData.py` and deletes `favorites.json` there; the APK clears `custom_characters` / `deleted_characters` / `edited_characters` / `favorite_characters` in device storage and rebuilds from the defaults in `data.py`. Write failures show an error and roll back on desktop; success shows a completion dialog. This cannot be undone |
| Empty-state quick add | When every character is deleted (0 characters), the home preview shows a hint line "Tap here to add a character" with an accent "＋ Add character" button underneath. Clicking it jumps straight to Settings → Character settings → Add character (desktop opens the Add character page directly and Back / Esc walks back to Character settings then Settings; the APK pushes the three pages so the system Back key unwinds them one by one). The hint and button follow the active language, disappear once the first character is created, and reappear when the last character is deleted |
| Operation prompts | Finishing an add / edit / delete shows a dialog whether it succeeded or failed (native message box on desktop, in-app dialog on the APK) |
| Favorites section | Tap "☆ Favorite" on the detail card to toggle. Favorites get their own section above the home Top 5 (header "★ Favorites · N · Click a card to select", names prefixed with ★, ordered by upcoming birthday among themselves, all shown even beyond five). It does **not affect the Top 5 below**: that always stays the five characters with the nearest birthday overall. A favorited character that belongs to the Top 5 appears in both sections (the Top 5 copy has no ★, and selection highlighting stays in sync); the favorites section disappears when nothing is favorited. Favorites are also listed first in the dropdown. **Manage**: Settings → Character settings → Manage favorites lets you view the current favorites (ordered by upcoming birthday) and "Remove favorite", or search and pick a non-favorite below and tap "☆ Favorite" to add it; the list shows up to 7 rows with a scrollbar, and when every character is favorited it says "All characters are already favorites". Desktop stores them in `%APPDATA%\CharactersBirthday\favorites.json`, APK in device storage `favorite_characters`; deleting a character also removes its favorite |
| Developer mode | Settings → Developer mode: once enabled, a "Test time" bar appears at the bottom of the main page — spin the year / month / day / hour / minute / second wheels to change the time (use the mouse wheel or drag the wheels on desktop), or shift by days/hours with the quick buttons / tap "Reset to now". The test time only affects this app's current time, countdown, Today/Tomorrow badges and birthday ordering; character data and the system clock are untouched. Turn developer mode off or restart the app to return to the real time |

The UI uses the soft Nord palette (defined in [app/theme.py](app/theme.py)) — clear contrast without being harsh:

| Purpose | Color |
| --- | --- |
| Window background | `#ECEFF4` |
| Header bar | `#2E3440` |
| Card / border | `#FFFFFF` / `#E5E9F0` |
| Accent (regular badge) | `#5E81AC` |
| Accent (birthday today) | `#D08770` |

## Layout

The window defaults to `380 × 640` (minimum `340 × 520`), is centered on screen at startup, and is split into five blocks from top to bottom:

1. **Dark header** — app title, current date and time (to the second), and the "Settings" button in the top-right corner
2. **Character picker** — a label plus a read-only dropdown (`DisplayName · EnglishName`)
3. **Detail card** — the selected character's name, `Birthday MM-DD · EnglishName`, and a second-level countdown to the next birthday
4. **Preview list** — "Next 5 birthdays": each card carries a rank badge, the name and birthday, and a remaining-days badge; clicking a card selects it and syncs the dropdown
5. **Footer summary** — for example "31 characters · showing top 5 by upcoming birthday"

## Quick start

### Run from source (Windows desktop)

Requires **Python 3.8+** (verified on 3.12 / 3.14). `tkinter` ships with the official installer — **there are no third-party dependencies at all**.

```bat
python main.py
```

> The font is hard-coded to `Microsoft YaHei UI` and DPI handling goes through `ctypes`, so the desktop build targets Windows.

### Windows desktop: installer and portable zip

Recommended one-shot build (requires PyInstaller and Inno Setup 6):

```powershell
pwsh -File build_windows_installer.ps1
# If Inno Setup is not in a default location: -Iscc "C:\...\ISCC.exe"
```

The script reads the version from [app/appInfo.py](app/appInfo.py) and produces:

- `dist\CharactersBirthday-v<version>-win64-setup.exe`: standard Inno Setup installer (Chinese wizard by default, English available). Installs by default to `C:\Program Files\CharactersBirthday`, requesting administrator privileges; creates Start Menu shortcuts (optional desktop shortcut), includes an uninstaller and an optional launch-after-install action. About 11 MB.
- `dist\CharactersBirthday-v<version>-win64.zip`: portable ZIP (about 13 MB), kept as an alternative. User data still goes to `%APPDATA%\CharactersBirthday`, never to the program folder.
- `dist\CharactersBirthday\`: PyInstaller onedir directory with read-only resources staged and ready to run.

**Only read-only resources live in the program folder**: the packaged `dist\CharactersBirthday\data\` contains just `lang\`, `icon.png` and `LICENSE`; character data and settings are not shipped with the app. Source runs, the ZIP and the installed build all initialize defaults from `app/defaultData.py`.

> The legacy `build.bat` still builds the portable PyInstaller folder only; it uses the same `CharactersBirthday.spec` (with icon) and copies only the read-only resources.

### User data folder and legacy data migration

The desktop build stores per-user writable data in:

```
%APPDATA%\CharactersBirthday\
├── characters_birthday_data.json   # current character birthdays
├── characters_name.json            # current display names
├── favorites.json                  # favorite keys (may be absent when empty)
├── settings.json                   # UI language etc. (may be absent if never changed)
└── .initialized                    # first-run migration/initialization marker
```

- Read-only resources (`lang/*.json`, `icon.png`, `LICENSE`) are read from `<install dir>\data`; the app can switch languages, add/edit/delete characters, manage favorites and restore initial settings even when installed under read-only Program Files.
- Each Windows user has an independent `%APPDATA%\CharactersBirthday`; it can be overridden with the `CHARACTERSBIRTHDAY_DATA_DIR` environment variable (tests / advanced use).
- **First-run migration** (when `.initialized` does not exist yet) looks for legacy data in this order:
  1. environment variable `CHARACTERSBIRTHDAY_LEGACY_DATA_DIR` (tests / advanced use);
  2. `legacy_data_source.txt` written by the installer: the optional "Old character data" wizard page lets you browse to the old portable `data` folder (or the old program folder); the installer only records the path and the app reads it on first launch; silent installs can pass `/LEGACY_DATA=<path>`;
  3. `<program dir>\data\` (old portable ZIP layout), only files that actually exist there.
- Migration copies only the existing files among `characters_birthday_data.json`, `characters_name.json`, `favorites.json` and `settings.json` into `%APPDATA%\CharactersBirthday`. It **never modifies or deletes the old folder** and never overwrites same-named files already present in the user folder. It then writes `.initialized` and never migrates again (so clearing favorites or changing language cannot be undone by stale legacy files). Without legacy data, two character JSON files are initialized from `app/defaultData.py` (31 defaults). The installer writes its pointer file in the system ANSI code page (GBK on Chinese Windows); the app accepts UTF-8 / GBK / system ANSI.
- If the old portable data is somewhere else and was not selected during installation, export character JSON from the old build and import it via "Export / Import character data" in the new build.
- **Uninstall** removes only the program folder, shortcuts and uninstall entry by default; it keeps characters/favorites/settings in `%APPDATA%\CharactersBirthday`. Delete that folder manually after uninstalling if you want everything removed (export a backup first).
- Installer sources live in [installer/CharactersBirthday.iss](installer/CharactersBirthday.iss) (Chinese translation `installer/ChineseSimplified.isl`, icon [installer/app.ico](installer/app.ico) generated from `data/icon.png`). Neither the installer nor the exe is Authenticode-signed yet, so Windows SmartScreen may show an "Unknown publisher" warning on first download/run.

**Key detail**: [app/paths.py](app/paths.py) separates the program/read-only resource directory (`app_dir()` / `resource_dir()`) from the user data directory (`user_data_dir()`); [app/userData.py](app/userData.py) prepares user data (migrating or creating defaults) at the start of `build_window()` before settings and characters are read. A PyInstaller build must contain the read-only resources `data\lang`, `data\icon.png`, `data\LICENSE`.

### Build the Android APK

```bash
cd apk
flet build apk . --arch arm64-v8a --yes --skip-flutter-doctor
```

This must be run **inside `apk/`** (`tool.flet.template.url = "flet-template"` in `apk/pyproject.toml` is resolved relative to the current working directory). The output is in `apk/build/apk/`. The first build downloads the Flutter SDK, the Android SDK and the notification plugin dependencies, so it takes a while.

**Release builds must be signed with the release key** — a debug-signed build fails to install over an already-signed copy with `INSTALL_FAILED_UPDATE_INCOMPATIBLE`. Use the bundled script, which reads the password from the keystore info file and never stores it in the repo:

```powershell
pwsh -File apk/build_apk_signed.ps1 -KeystoreInfo "<your charactersbirthday-keystore-info.txt>"
```

By default the script builds **both** ABIs in turn — **arm64-v8a** (most Android phones) and **x86_64** (x86_64 emulators / Intel devices) — and copies the distinctly named artifacts into `dist/`:

- `CharactersBirthday-v<version>-arm64-v8a.apk`
- `CharactersBirthday-v<version>-x86_64.apk`

Publish both APKs as separate release assets, keeping the architecture suffix in each filename. Pass `-Arch x86_64` (or `-Arch arm64-v8a`) to build a single ABI, or `-DryRun` to validate the passwords, version and arguments without building.

`build_apk.bat` in the same folder is an unsigned (debug) quick build, only meant for emulators or fresh installs.

See [apk/README.md](apk/README.md) for details.

## Project structure

```
CharactersBirthday/
├── main.py                     # Desktop entry point (the only startup code)
├── app/                        # Desktop implementation — all logic lives in this package
│   ├── __init__.py
│   ├── window.py               # UI assembly: header / dropdown / detail countdown / Top-5 cards / scroll area
│   ├── calendarView.py         # Birthday calendar window: Monday-first month grid with names under real dates
│   ├── theme.py                # Color and font-size constants
│   ├── appInfo.py              # Version and repository URL (used by the "About" page)
│   ├── mitLicense.py           # Full MIT License text (collapsible on the About page)
│   ├── remainDays.py           # Remaining days, next-birthday instant, second-level countdown
│   ├── fileOperations.py       # Read/write character & favorite JSON under %APPDATA%\CharactersBirthday
│   ├── settings.py             # Desktop settings persistence (UI language → %APPDATA%\CharactersBirthday\settings.json)
│   ├── paths.py                # Program/read-only resource dir, user data dir (%APPDATA%\CharactersBirthday), legacy dir
│   ├── userData.py             # First-run migration of legacy data/ user files; init default characters
│   ├── characterTransfer.py    # Character JSON export/import (validation, merge, rollback)
│   └── translator.py           # Read read-only resource data/lang/*.json and fill placeholders
├── data/                       # Bundled default character data (source), three language JSONs, app icon
├── build.bat                   # PyInstaller one-shot build (portable directory)
├── build_windows_installer.ps1 # PyInstaller + portable ZIP + Inno Setup installer build
├── installer/                  # Inno Setup script, Simplified Chinese translation, app.ico
├── CharactersBirthday.spec     # PyInstaller config (onedir + windowed + icon)
├── LICENSE                     # MIT license
└── apk/                        # Android version (standalone Flet project; root main.py entry + app/ implementation package)
    ├── main.py                 # Minimal entry (imports app.birthdayApp.main, then ft.run)
    ├── app/                    # APK Python package (same camelCase naming convention as desktop app/)
    │   ├── __init__.py
    │   ├── birthdayApp.py      # BirthdayApp controller: composes mixins, owns state, starts the app
    │   ├── homeView.py         # Home widgets/cards/detail refresh, language persistence, per-second tick
    │   ├── settingsViews.py    # Settings menu, favorites manager, language, developer entry, about
    │   ├── characterViews.py   # Add / edit / delete character sub-pages
    │   ├── transferView.py     # Export/import character data page, file picker, import merge
    │   ├── characterActions.py # Favorites, add/edit/delete, restore defaults, startup storage load
    │   ├── developer.py        # Developer-mode test clock and bottom control bar
    │   ├── notifications.py    # Birthday system notification scheduling (AlarmManager)
    │   ├── calendarView.py     # Birthday calendar page: month grid, month navigation, real-date filtering
    │   ├── uiWidgets.py        # Shared page skeleton/buttons/search selector/result dialog
    │   ├── theme.py / constants.py / clock.py / birthdayCore.py / transfer.py / storage.py
    │   └── data.py             # Embedded data (avoids Android asset-directory issues)
    ├── logs/                   # Archived APK build logs (*.log ignored by .gitignore)
    ├── pyproject.toml          # App name, package id, notification dependency and permissions
    ├── assets/icon.png         # App icon
    └── flet-template/          # Custom Android build template (see below)
```

The two versions are **completely independent**: the desktop build never references `apk/`, and the APK never references the root Python modules. The only things kept in sync are the palette, font sizes and data.

## Data format

### Character birthdays

[data/characters_birthday_data.json](data/characters_birthday_data.json) — keys are the characters' **English names** (the program's unique IDs), values are `MM-DD`:

```json
{
    "OumiShiori": "04-01",
    "NanamiTōko": "02-19"
}
```

If a character has no birthday, it still appears in the dropdown but is sorted last and its remaining days show as blank.

If a character's in-setting birthday does not exist in the real calendar (for example 月見ヤチヨ from 超かぐや姫！ is officially **August 32**), just write it as `MM-DD` — `08-32`. The app treats it as the moment right after August 31 (September 1, 00:00) for the countdown: on August 31 it shows 1 day left, and at midnight on September 1 it rolls over to next year — so that "birthday" is never actually reached and never shows "today". The add dialog accepts days 1–32, so `8-32` can be entered directly.

### Display names

[data/characters_name.json](data/characters_name.json) — its keys must **match the file above exactly**:

```json
{
    "OumiShiori": "近江汐莉"
}
```

The UI shows "DisplayName · EnglishName", and the English name doubles as the internal key for dropdown and card selection.

### Adding a character

**Option 1 — inside the app.** Click **Settings** → **Character settings** → **Add character** and fill in the key, display name and birthday, then save (on the APK this is a full page with a back arrow). The desktop build immediately rewrites both JSON files; the APK keeps custom characters in the device's local storage (it does not touch the embedded `data.py`, and they are removed when the app is uninstalled). Either way the UI refreshes right away with the new character selected, and the page stays open so you can keep adding.

- The key is required and must not collide with an existing one. The display name may be left empty — the key is then used as the name.
- The birthday accepts `MM-DD`, `M-D`, `MM/DD`, `MM.DD` and similar; it is normalized to `MM-DD` on save. `02-29` is valid.

**Option 2 — edit the JSON by hand.** Add the same key to **both** `characters_birthday_data.json` and `characters_name.json`; if you also maintain the APK build, sync `BIRTHDAYS` and `NAMES` in [apk/app/data.py](apk/app/data.py).

The order of entries in the JSON files does not matter — everything is re-sorted by remaining days at startup.

### Editing a character

Open **Settings** → **Character settings** → **Edit character**, type a key or name into the search box and click a result (or press Enter) to select the character — the key / name / birthday fields are prefilled with its current values — change what you need and press **Save**. Changing the key renames the character (the old key disappears); a key must not collide with another character.

- **Desktop**: the two JSON files under `%APPDATA%\CharactersBirthday\` are rewritten in place; after saving, the main screen refreshes and selects that character, and the edit page stays open with the updated values.
- **APK**: the packaged `data.py` cannot be rewritten, so edits are stored on the device in `edited_characters` (`{"key": {"name": "display name", "birthday": "MM-DD"}}`) and re-applied to memory at startup; characters added in-app are updated directly in `custom_characters`.

### Deleting a character

Open **Settings** → **Character settings** → **Delete character**, filter by key or display name in the search box, and tick one or more characters in the checkbox list (**nothing is preselected** to avoid accidental deletion; selections hidden by a search remain selected; "Select all" ticks the current filtered results and "Clear selection" clears every selection; the summary shows the selected count and a preview of up to 4 names, longer lists end with `… (+N)`). Click **Delete**: one selected character keeps the original single-character confirmation, while two or more show `Delete the following N characters?` with up to 5 names. Confirming deletes the batch at once and refreshes the page (selection cleared, candidates rebuilt from the remaining characters); cancelling changes nothing.

- **Desktop**: removes all selected keys from `characters_birthday_data.json`, `characters_name.json` and `favorites.json` in one operation. The three files are snapshotted byte-for-byte before writing; if any write fails it rolls back as far as possible and reports "Delete failed", otherwise it shows "Deleted N characters: …". This cannot be undone from the app (git can still restore the file).
- **APK**: characters added in-app are removed from `custom_characters`; built-in or renamed keys each get a tombstone in `deleted_characters`, with `edited_characters` entries and favorite references cleared, and stay hidden after a restart; their scheduled birthday reminders are cancelled one by one. To restore one, add it back with **＋ Add character** using the same key and fill in the birthday again — the tombstone is cleared automatically.

**When every character is deleted (zero characters)**: the detail card shows "No data" and `--`, the dropdown is empty, the preview keeps only "Preview · Upcoming Top 0 · Click a card to select" and the footer "0 characters…", and the favorite button is disabled. Below the preview title a hint line reads "**Tap here to add a character**" ("点我添加角色" in Chinese) with an accent-coloured "**＋ Add character**" button underneath. Clicking it opens the Add character page directly (skipping the Settings menu and Character settings menu); Back / Esc walks back layer by layer (Add character → Character settings → Settings → home). The hint and button are translated live when the language changes. Once the first character is created through this entry, the hint and button disappear and the card appears; Edit and Manage favorites show "No data", Delete shows "No characters to delete". You can also restore the 31 defaults with **Restore initial settings**.

| Export / Import character data | Settings → Character settings → "Export / Import character data": export to a JSON file with an optional "Also export default characters" checkbox (unchecked by default → only characters you added are exported); import merges by key, overwriting name and birthday for existing keys while other characters and favorites stay unchanged; with zero characters a hint is shown and export is blocked, but import still works to restore characters |
| Export / Import JSON format | Export filename `CharactersBirthday_YYYYMMDD_HHMMSS.json`, UTF-8 with indentation: `{"app": "CharactersBirthday", "format": 1, "exported_at": "...", "includes_default": false, "count": N, "characters": [{"key": "...", "name": "...", "birthday": "MM-DD", "default": false}]}`; defaults are identified by the app's 31 built-in keys (a renamed built-in counts as an added character) |

### Birthday calendar

Click **Calendar** at the top right of the home screen (a separate calendar window on desktop, a full page on APK with the back arrow returning home):

- Seven columns Monday–Sunday with **equal-sized square cells** (fixed 96×96 px on desktop; APK computes the side from the page width, clamped to 40–72dp — about 48dp on a phone); blank leading/trailing cells and days without birthdays keep the same square size; each cell shows its day number and **the display names of characters whose birthday is that day underneath** (up to 3 on desktop, 2 on small APK squares and 3 on wider ones, then "+N more")
- **The weekday header (Mon–Sun) is pinned at the top and never scrolls with the dates**; the date area scrolls independently (scrollbar and mouse wheel on desktop; swipe the date grid on APK). Resizing the window or viewport only changes how many rows are visible, never the square cell size; changing month resets the date area to the top of that month
- Today's cell has a light-blue background and thick accent border; birthday dates use accent colours for the day number, names and border
- **Clicking a birthday date returns to the home screen and automatically selects the character**: birthday cells show a hand cursor. When only one character has a birthday that day, clicking the cell background or day number selects that character immediately; when several share the date (for example 04-10), clicking the cell background or day number first opens a "Choose a character" dialog listing every birthday character of that day (including those folded into "+N more" in the cell). Picking one closes the dialog and calendar and selects that character on the home screen; Cancel/Esc keeps the calendar open without changing the selection. When more than 5 characters share the date, the chooser's role list is fixed to a 5-row-high viewport and can be scrolled with its scrollbar or the mouse wheel while the title, prompt and Cancel button stay fixed. Clicking a specific character name always selects that character directly. The main window is then brought to the front and focused, with the home dropdown, card highlight and detail countdown switched to that character; days without birthdays are not clickable
- The header shows the current year/month and "N birthdays this month"; **◀ Previous month / Next month ▶ / This month** navigate months across year boundaries; on APK changing month replaces the calendar page in place instead of growing the back stack
- **Only real calendar dates are shown**: fictional birthdays such as `08-32` never appear (for example 月見ヤチヨ is omitted); `02-29` appears only in leap-year February (non-leap February has 28 days and no 29 cell)
- Uses the current character data (including added/edited characters; deleted ones are absent) and the active UI language (Chinese / English / Japanese)

### Restoring initial settings

Open **Settings** → the red **Restore initial settings** button at the bottom, confirm, and the app returns to its initial state:

- Characters added on this device are removed: desktop overwrites `%APPDATA%\CharactersBirthday\characters_birthday_data.json` and `characters_name.json` from the bundled defaults in [app/defaultData.py](app/defaultData.py); the APK clears `custom_characters` in device storage
- All favorites are cleared: desktop deletes `%APPDATA%\CharactersBirthday\favorites.json`; the APK clears `favorite_characters`
- Key / name / birthday edits of default characters are reverted and deleted default characters come back (the APK clears `edited_characters` and `deleted_characters`, then rebuilds memory from the defaults in `data.py`)
- Developer mode is turned off and the real time is restored (developer mode is a setting whose initial state is off)
- **The language setting is kept**: whatever language is active (中文 / English / 日本語) stays active, including titles, buttons and success/failure messages
- Desktop backs up all three files byte-for-byte and rolls back if writing fails, showing "Failed to restore initial settings: …"; the APK shows the same failure dialog on a storage write error and keeps its in-memory state unchanged
- On success a completion dialog appears, the home screen shows the default characters and Top 5 again, and the nearest-birthday character is selected. The APK also cancels scheduled birthday alarms for characters that no longer exist (custom / renamed keys) and reschedules alarms for the default characters
- This cannot be undone (back up `%APPDATA%\CharactersBirthday\` first if you want to keep custom characters)

### Export / Import character data

Entry: **Settings → Character settings → Export / Import character data**. The page top shows "Current characters: N in total — M default, K added by you."

**Empty states**
- With no characters at all, the page shows a red hint: "There are no characters right now, so nothing can be exported. You can still import a character data file to restore characters." Clicking Export — checked or not — only shows "There are no characters to export." and never opens a save dialog. The Import button remains usable to restore characters from a data file.
- With only default characters and no added ones, clicking Export while "Also export default characters" is unchecked shows "You have no added characters to export (only default characters exist)." and does not create an empty file.

**Export**
- The checkbox "Also export default characters" is **unchecked by default**: only characters you added (keys not in the built-in defaults list) are exported. Checked → all current characters (defaults + added) are exported.
- Only **currently existing** characters are exported: a default character whose name/birthday was edited keeps the edited values; deleted default characters are absent. Defaults are identified by the app's 31 built-in keys; a renamed built-in is treated as an added character.
- Desktop opens the native Save As dialog (default filename `CharactersBirthday_YYYYMMDD_HHMMSS.json`, `.json` extension); the APK uses the system save UI (`FilePicker.save_file`, writing directly to the chosen location).
- Cancelling produces no message; success shows "Exported N character(s) to: <path>"; write errors show "Export failed: …".

**Import**
- Choose a JSON file exported by this app (`.json`); cancelling produces no message. The whole file is validated first: invalid JSON → "Import failed: the file is not valid JSON."; missing `app: "CharactersBirthday"` / `format: 1` / `characters` list, empty key, invalid birthday, duplicate key, etc. → "Import failed: invalid format or not a character data file exported by this app."; an empty `characters` list → "Import failed: the file contains no characters to import." No error path changes existing data.
- After validation a confirmation asks "Import N character(s)? Characters with the same key will be overwritten; other characters and favorites stay unchanged." Cancelling changes nothing.
- On confirm the data is **merged by `key`**:
  - Key absent → character is added;
  - Key present → display name and birthday are overwritten from the file;
  - Characters not in the file stay unchanged; the favorites list stays unchanged (nothing is auto-favorited or unfavorited);
  - On the APK built-in default keys clear their deletion tombstones; an imported value differing from the built-in default is stored as an edit override, an equal value clears the override; non-default keys update the custom entry or existing rename record.
- Completion shows "Import complete: X added, Y updated." and refreshes both the home screen and the page counters.
- On a write failure the desktop build restores both character JSON files byte-for-byte and shows "Import failed: …"; the APK makes a best-effort rollback of keys already written, keeps in-memory data unchanged and shows "Import failed: …". On the APK birthday reminders for imported/updated characters are rescheduled; on desktop the new data is used immediately (settings such as alarms are app-only).
- Restoring from zero characters: simply import a previously exported JSON file (a full backup with "Also export default characters" checked is recommended).

### Text and localization

[data/lang/](data/lang) contains `zh.json` / `en.json` / `ja.json`; all three must share exactly the same key set, and values accept `str.format` placeholders:

| Placeholder | Used by |
| --- | --- |
| `{top}` | `preview_title`, `total_count` (size of the Top-N list) |
| `{n}` | `total_count` (total number of characters) |
| `{year}` `{month}` `{day}` `{hour}` `{minute}` `{second}` | `date_format` (the date and time in the header, zero-padded) |

**Persisting the language choice (desktop / APK)**

Desktop:
- Choosing a language in Settings → Language settings atomically writes `%APPDATA%\CharactersBirthday\settings.json` (for example `{"language": "en"}`); relaunching the exe reads it back and keeps the last language
- If the file is missing, corrupt, or holds an unsupported value (only `zh` / `en` / `ja` are accepted), the app falls back to Chinese without blocking startup
- `%APPDATA%\CharactersBirthday\settings.json` is a local user preference and is not shipped with the repository. **Restore initial settings** only resets character data and favorites and never touches this file, so the language is kept
- If saving fails (for example the program folder is read-only), a dialog says the language was switched but could not be saved: the new language applies to this session only and will not be kept after exit; the previous settings file stays intact
- To reset back to Chinese manually, close the app and delete `%APPDATA%\CharactersBirthday\settings.json`

APK:
- Choosing a language in Settings → Language settings immediately writes `zh` / `en` / `ja` to the `app_language` key in device SharedPreferences. On relaunch (including after a force-stop) the app reads it back together with character data during startup and refreshes all texts, countdown badges and birthday-reminder wording, keeping the last language
- A missing, non-string or unsupported `app_language` value is ignored and the app stays in Chinese; character loading is unaffected
- **Restore initial settings** only clears the four character-data keys (`custom_characters` / `deleted_characters` / `edited_characters` / `favorite_characters`) and never removes `app_language`, so the language survives reset and relaunch
- If saving to storage fails, a dialog says the language was switched but could not be saved: the new language applies to this session only and will not be kept after restart; the previously saved value is not overwritten (rapid consecutive switches are written in order, ending with the last choice)
- To return to Chinese, clear the app's data or reinstall it (or remove the `app_language` key)

**Adding a language** takes three changes:

1. Create `data/lang/xx.json` (same keys as `zh.json`)
2. `LANG_ORDER` and `LANG_NAMES` near the top of [app/window.py](app/window.py)
3. APK: `LANG_ORDER` / `LANG_NAMES` in [apk/app/constants.py](apk/app/constants.py), plus `TRANSLATIONS` in [apk/app/data.py](apk/app/data.py)

> `birthday_notification` (the birthday notification text) is an APK-only key: it lives in `apk/app/data.py` and is not part of `data/lang/*.json`.

## Build artifacts and version control

The repository **only tracks source code**; everything a build produces is excluded through [.gitignore](.gitignore):

| Ignored | Reason |
| --- | --- |
| `/build/` | PyInstaller intermediates (`.toc`, `PYZ`, staged exe, …) |
| `/dist/` | Packaged exe folder, portable ZIP and Windows setup.exe installer |
| `/apk/build/` | The Android project generated by `flet build`; can exceed 1 GB |
| `__pycache__/`, `*.py[cod]` | Python bytecode cache |
| `.idea/`, `.venv/` | IDE settings and virtualenv |
| `*.log`, `*.zip` | Build logs and release packages |
| `.gradle/`, `.dart_tool/`, `/apk/.flet/` | Gradle / Flutter caches |

**Exception**: `apk/flet-template/` must be committed — it is a **hand-modified** copy of the official template, not generated output. The modifications are:

- `isCoreLibraryDesugaringEnabled = true` + `coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.4")` — `flutter_local_notifications` uses APIs such as `java.time`, which require desugaring below `minSdk` 26
- `multiDexEnabled = true` — `serious_python` plus the notification plugin pushes the method count past 64K
- `jniLibs` `pickFirsts` / `excludes` — works around AGP conflicts when `.so` files come from multiple sources

`flet build` has no pre-build hook, so the Gradle configuration cannot be patched after the project has been generated; pointing `tool.flet.template.url` at this custom template is the only way.


## Development notes

- To check the midnight rollover: at the end of `app/window.py` there is a commented-out "simulate +1 day" test block (including a test button). Uncomment it temporarily and delete it once you are done.
- To change colors or font sizes, edit [app/theme.py](app/theme.py) (desktop) and the constants with the same names at the top of [apk/main.py](apk/main.py) (APK).
- `_make_date` / `_make_datetime` in both `app/remainDays.py` and `apk/main.py` implement the leap-day fallback — keep them in sync when changing either.
- **The version number lives in three places** and must be kept in sync: [app/appInfo.py](app/appInfo.py) (desktop "About" page), `project.version` in [apk/pyproject.toml](apk/pyproject.toml) (packaging and APK version name), and `APP_VERSION` in [apk/app/data.py](apk/app/data.py) (APK "About" page).

## Notes on the data

Birthday data was compiled from public sources and is intended for personal use and reference only; where it differs from official settings, the official version wins. Character names and the related works remain the property of their original authors and rights holders.

The data itself is dedicated to the public domain under CC0 1.0 and is free to reuse — see [data/LICENSE](data/LICENSE).

<details>
<summary><b>Bundled characters (31, grouped by source work)</b></summary>

| English name (JSON key) | Display name | Birthday | Source work (official site) |
| --- | --- | --- | --- |
| `OumiShiori` | 近江汐莉 | 04-01 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `YashiroMiko` | 社美胡 | 10-22 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `YaotoseHinako` | 八百歳比名子 | 07-02 | [私を喰べたい、ひとでなし](https://wata-tabe.com/) |
| `MiyagiShiori` | 宮城志緒里 | 09-25 | [週に一度クラスメイトを買う話](https://promo.kadokawa.co.jp/fantasiabunko/special/202302shuichi/) |
| `SendaiHatsuki` | 仙台葉月 | 08-23 | [週に一度クラスメイトを買う話](https://promo.kadokawa.co.jp/fantasiabunko/special/202302shuichi/) |
| `AdachiSakura` | 安達桜 | 10-19 | [安達としまむら](https://www.tbs.co.jp/anime/adashima/) |
| `ShimamuraHōgetsu` | 島村抱月 | 04-10 | [安達としまむら](https://www.tbs.co.jp/anime/adashima/) |
| `KinoHimari` | 木野ひまり | 07-18 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `AsanaGiyori` | 朝凪依 | 11-26 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `MizukguchiAki` | 水口亜季 | 04-12 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `IzumiShiho` | 泉志帆 | 10-16 | [ささやくように恋を唄う](https://sasakoi-anime.com/) |
| `KamiinaBotan` | 上伊那ぼたん | 04-07 | [上伊那ぼたん、酔へる姿は百合の花](https://kamiina-botan.com/) |
| `TonamiIbuki` | 砺波いぶき | 08-08 | [上伊那ぼたん、酔へる姿は百合の花](https://kamiina-botan.com/) |
| `NanamiTōko` | 七海燈子 | 02-19 | [やがて君になる](https://yagakimi.com/) |
| `KoitoYū` | 小糸侑 | 04-05 | [やがて君になる](https://yagakimi.com/) |
| `AmaoriRenako` | 甘織れな子 | 03-03 | [わたなれ](https://www.watanare-anime.com/) |
| `KoyanagiKaho` | 小柳香穂 | 04-10 | [わたなれ](https://www.watanare-anime.com/) |
| `AmaoriHaruna` | 甘織遥奈 | 05-28 | [わたなれ](https://www.watanare-anime.com/) |
| `KotoSatsuki` | 琴紗月 | 07-26 | [わたなれ](https://www.watanare-anime.com/) |
| `ŌdzukaMai` | 王塚真唯 | 08-31 | [わたなれ](https://www.watanare-anime.com/) |
| `SenaAjisai` | 瀬名紫陽花 | 12-12 | [わたなれ](https://www.watanare-anime.com/) |
| `Anisphia` | アニスフィア | 04-16 | [転生王女と天才令嬢の魔法革命](https://tenten-kakumei.com/) |
| `Euphyllia` | ユフィリア | 11-10 | [転生王女と天才令嬢の魔法革命](https://tenten-kakumei.com/) |
| `TotsukiShīna` | トツキ・シーナ | 11-14 | [きみが死ぬまで恋をしたい](https://kimishinu-anime.com/) |
| `KagariMimi` | カガリ・ミミ | 12-03 | [きみが死ぬまで恋をしたい](https://kimishinu-anime.com/) |
| `SakayoriIroha` | 酒寄彩葉 | 05-11 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `Kaguya` | かぐや | 07-12 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `RunamiYachiyo` | 月見ヤチヨ | 08-32 | [超かぐや姫！](https://www.cho-kaguyahime.com/) |
| `ClaireFrancois` | クレア・フランソワ | 03-28 | [私の推しは悪役令嬢。](https://wataoshi-anime.com/) |
| `RaeTaylor` | レイ・テイラー | 07-19 | [私の推しは悪役令嬢。](https://wataoshi-anime.com/) |
| `Tohru` | トール | 06-30 | [小林さんちのメイドラゴン](https://maidragon.jp/) |

> Work titles are given in the original Japanese; the links point to **official sites** (TV anime official site or the publisher's special page). 「わたなれ」 is the official short title of 『わたしが恋人になれるわけないじゃん、ムリムリ！（※ムリじゃなかった!?）』. The original 「安達としまむら」 site (`adashima.jp`) is no longer online, so the TBS anime site is linked instead.

</details>

## License

**Source code** is released under the [MIT License](LICENSE), Copyright (c) 2026 近江汐莉.

**Character birthday data** (in `data/`, plus the identical copy in `apk/app/data.py`) is released under [CC0 1.0](data/LICENSE) and dedicated to the public domain: you may copy, modify and redistribute it freely — even commercially — with no attribution required.

The following are not covered by the above and remain the property of their respective owners:

- **Character names and the related works** — copyright their original authors and rights holders; this project merely collects and displays them for personal use. The CC0 dedication covers only the birthday data and UI strings, and neither does nor intends to change the ownership of the character names or the works.
- **`apk/flet-template/`** — derived from the official Flet Flutter build template; its licensing follows the upstream Flet project.
