<p align="center"><img src="nas_assistant/web/logo.svg" width="120" alt="NAS Assistant"></p>

<h1 align="center">NAS Assistant</h1>

<p align="center">Your family cloud, at home, inside Home Assistant.</p>

A local alternative to iCloud Family Sharing: every Home Assistant user gets a private space,
plus a folder shared with the whole family, on a dedicated disk of your choice.

<p align="center"><img src="docs/screenshots/home.jpg" width="900" alt="The NAS Assistant home page: storage, latest photos, recent files and what the family shared"></p>

- 🔒 A private space for every HA user, no new accounts
- 🏠 iCloud-style welcome page: storage, latest photos, recent files, family activity
- 🖼️ Apple-style photo and video gallery: monthly timeline, full-screen viewer, iPhone HEIC photos
- 👨‍👩‍👧 Shared Family folder
- 🗂️ Collections: photo albums and document dossiers, personal or shared with the family
- ❤️ Favorites for photos, videos, files and folders
- 🗂️ Files catalogued by type (photos, videos, music, documents, archives); rename and move with a menu or drag and drop
- ♻️ Recently deleted: undo, restore to the original folder, or delete forever
- 🔌 Plug and play: known disks are taken back by themselves, new ones announced with a Home Assistant notification
- 📡 TVs of the house: the TV finds NAS Assistant among its sources (DLNA, Family only, off by default)
- 📺 Watch on the TV: photos, videos and slideshows on any TV Home Assistant knows (Cast, Samsung, LG, Apple TV…)
- 🗂️ Other files on the disk: browse what was already on a disk (read only) and copy it into My space or Family
- 💽 Disks page: give a new disk a role (nightly backup, or extra storage joined to the NAS) and change it any time; initialize it only if you decide; no need to turn off protection mode
- ✨ Memories: "On this day" in the years before, and a little film of them with slow zooms, crossfades and music, for the phone or the TV
- 🔒 Tailscale, recommended and set up for you: the network drive from anywhere, privately, no size limit
- 🔗 Share a link: photos, an album or a folder for someone without Home Assistant, in any browser, with an end date and an optional password
- 🚚 Outgrown the disk? **Move the NAS here** copies everything, Immich's photos included, to a bigger disk while the NAS keeps working, checks every file and switches over; the old disk stays untouched until you choose to erase it
- 🛡️ Add a second disk and nightly backups unlock: incremental copies with 30 days of previous versions
- 💽 Dedicated disk, any size: HA backups stay on the main disk
- 🧷 Uses your disk as is (ext4, exFAT, NTFS): nothing is formatted unless you ask
- ⏯️ Resumable uploads that survive dropped connections and large videos
- 🌍 Speaks your language: follows your Home Assistant profile (English, Italiano, Español, Français, Deutsch)
- 📱 Phone backup with the free **Immich** app (iPhone and Android): NAS Assistant installs Immich with one button, makes an account for each person, and their photos land in their own space. A step-by-step guide with a QR code to get the app, ticked off by itself when the first photos arrive. Its photos are deleted from NAS Assistant like any other file: they go to Immich's own trash, shown in Recently deleted
- 💻 From the computer, like a network drive: the Mac's Finder sees NAS Assistant under Network (also Windows and the Files app of iPhone and iPad), with a name and password for each person, no Samba share add-on. Away from home the same folders open in the Finder at the public address (WebDAV). Each person sees their own space and Family; deleting goes to Recently deleted
- 📲 Background uploads from the iPhone with an iOS Shortcut (Share menu or nightly automation)
- 🧪 [NAS Assistant app](https://github.com/ovlas/nas-assistant-app) for iPhone and Android (beta, not in the stores)
- 🏠 Everything stays local

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/photos.jpg" alt="Photo gallery with a monthly timeline"><br><b>Photos</b>: a monthly timeline of everything on the disk</td>
    <td width="50%"><img src="docs/screenshots/select.jpg" alt="Several photos selected, with the Download, Move, Collection, Favorites and Delete actions"><br><b>Select</b>: pick many items, then download, move, collect, favorite or delete them</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/viewer.jpg" alt="Full-screen photo viewer"><br><b>Viewer</b>: full screen, with favorites, albums and watching on the TV</td>
    <td><img src="docs/screenshots/collections.jpg" alt="Albums and dossiers"><br><b>Collections</b>: albums and dossiers, personal or shared with the family</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/screenshots/files.jpg" alt="File list filtered by type, with folders and favorites"><br><b>Files</b>: folders, types and favorites</td>
  </tr>
</table>

Made for the phone too:

<p align="center">
  <img src="docs/screenshots/phone-home.jpg" width="260" alt="Home page on a phone">
  <img src="docs/screenshots/phone-photos.jpg" width="260" alt="Photo gallery on a phone">
  <img src="docs/screenshots/phone-select.jpg" width="260" alt="Selecting photos on a phone">
</p>

<sub>Screenshots use demo data: the pictures are drawn for the occasion, the documents are dummies and the disk size is simulated.</sub>

## Installation

[![Add repository to my Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fovlas%2Fnas-assistant)

1. Settings → Apps (Add-ons before Home Assistant 2026.2) → the store → ⋮ → Repositories → add `https://github.com/ovlas/nas-assistant`
2. Install **NAS Assistant** and start it
3. Open **NAS Assistant** from the sidebar and choose the disk

Full guide: [nas_assistant/DOCS.md](nas_assistant/DOCS.md) · Changes: [CHANGELOG](nas_assistant/CHANGELOG.md) · Architecture and roadmap: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## Before you trust it with your photos

- **Keep a second copy.** NAS Assistant is a young project, used so far on a handful of installations. Set up the nightly backup to a second disk, and keep another copy of what you can't lose.
- **What it is allowed to do.** To mount and check disks it asks for `SYS_ADMIN` and `SYS_RAWIO`, but since 1.2 it runs inside its own AppArmor profile ([`apparmor.txt`](nas_assistant/apparmor.txt)): it may mount only its own disks, on its own folders, and write only there and in its settings. It has no full hardware access: Home Assistant gives it only the disks chosen for it, with protection mode on. It uses the host network (so smart TVs find its media server, and computers its network drive) and the Supervisor's *manager* role (used only to install and set up Postgres and Immich when an administrator presses **Install Immich**). Home Assistant rates it 5 out of 8; each of those two costs a point.
- **Files are not encrypted on the disk.** Private spaces are enforced by the add-on: whoever has the disk, or admin access to the machine, can read them.
- **Found a problem?** Please [open an issue](https://github.com/ovlas/nas-assistant/issues). For a security problem, don't include details that could help an attacker: ask for a private contact first.

## Translations

The UI picks the language of your Home Assistant profile, then your browser's, then English.
To add a language, copy the `en` block in [`nas_assistant/web/i18n.js`](nas_assistant/web/i18n.js)
and add a file in [`nas_assistant/translations/`](nas_assistant/translations) for the add-on options. Pull requests welcome!

## Local development

```bash
cd nas_assistant
pip install -r app/requirements.txt
NAS_ROOT=/tmp/nas NAS_DEV_TRUSTED_IP=127.0.0.1 python -m uvicorn app.main:app --port 8456
curl -H "X-Remote-User-Id: test" http://127.0.0.1:8456/api/me
```

License: MIT
