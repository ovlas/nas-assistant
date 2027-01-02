# NAS Assistant

Your family cloud, at home. Every Home Assistant user gets a private space for photos and files,
plus a **Family** folder shared with everyone, on a dedicated disk of your choice.

The interface follows the language of your Home Assistant profile
(English, Italiano, Español, Français, Deutsch), then your browser's, then English.

## Before you start

You need a dedicated USB or SATA disk, any size. Home Assistant backups stay on the main disk and never include NAS files.

## Choosing the disk

Leave **Protection mode** on: it is never needed to turn it off.

1. Plug in the disk and open **NAS Assistant** from the sidebar (as an administrator).
2. Your disks are listed (never the Home Assistant system disk): press **Use as the NAS disk** on the partition you
   want. Your existing files stay where they are: nothing is formatted. NAS Assistant restarts to apply it
   (Home Assistant grants the add-on access to that disk only).
3. A brand new disk with no filesystem shows **Initialize…** instead: it runs only when you press it and type the
   confirmation word.

You can also pick the partition yourself in **Configuration → NAS disk device**.

Supported filesystems: ext4, exFAT, NTFS. The disk is mounted again at every restart.
If it is missing, NAS Assistant writes nothing to the main disk.

## Disks

Administrators find **Disks** in the sidebar: the disks connected to Home Assistant (never its own system disk),
what each one is used for and how full it is. A free disk can be given a role, and you can change it later:

- **Use for backups**: every night the NAS is copied onto it, on its own (see below).
- **Use as extra storage**: more room, joined to the NAS disk. Its files appear in the same *Files*,
  *Shared files*, *Photos* and *Videos* as the others, with the same per-user privacy, and its free space adds up. New files go
  to the NAS disk while it has more than 20 GB free (usually the faster disk: an extra disk may be an old USB 2
  drive), then to the disk with the most free space; files can be moved anywhere. Each disk keeps
  its own trash. It is included in the nightly backup. A disk that was used by NAS Assistant before (also as the NAS
  disk) brings its files back as they were.
- **Move the NAS here**: to change the NAS disk for a bigger one (say 500 GB → 2 TB). Everything moves: every
  person's space, Family, Recently deleted, collections and favorites, and Immich's photos (faces, albums and all stay
  as they are in Immich). While it copies the NAS keeps working; at the end it pauses for a minute (the page says so, the
  network drive, the TV server and Immich stop), copies the last changes and checks every file (there, same size).
  Then it restarts from the new disk. Anything wrong on the way, and the NAS simply goes on from the old disk.
  The old disk is never erased: only its filesystem serial (UUID) changes, because Immich keeps its photos' paths
  with the disk's name in them: the new disk takes that name (as its serial on exFAT, or its label on ext4), so Immich
  finds everything without changing anything. The new disk must be empty (a new one is initialized first, on your
  request) and bigger than what is on the NAS. Afterwards the old disk is a full copy: keep it like that, or **Erase it
  and use it for backups** / **as extra storage**. Before erasing, NAS Assistant checks by itself that it is still
  exactly the disk everything was copied from (same files, same sizes); if anything changed, nothing is erased. Until
  it is erased it is never joined as extra storage (its files would all show twice).
- **Eject safely**, next to each disk's name: finishes writes and unmounts the disk so you can unplug it.
  The TV media server pauses on its own while a disk is ejected (it keeps files open on it) and is back right away
  for the disks still connected.
  For the backup and extra-storage disks, plug it back in and **Put back as …** restores its role in one tap.
  Ejecting the NAS disk asks twice and pauses the NAS for everyone; plug it back in and press **Reactivate**.
- **Use … instead** switches a disk between the two roles, **Stop using it** frees it. Changing roles never erases
  anything: NAS Assistant only ever writes inside its own folder on these disks ("NAS Assistant" or
  "NAS Assistant Backup"), then restarts to apply the change. This works with protection mode on.
- If the NAS can't use a disk's filesystem (a brand new disk, or one formatted for a Mac), **Initialize…** appears.
  It runs only when you press it and type the confirmation word; it erases that disk and makes it ext4.
- The NAS disk, any other partition of the same physical disk, and the Home Assistant system disk are never
  initialized or given a role.
- A disk that doesn't appear is not visible to Home Assistant itself: check its power supply, cable and USB port.

## Uploading

Drag files or whole folders onto the page, or press **Upload** (files) or **Folder** (a folder with everything in
it, subfolders included). A Mac app is a folder too: drag it to upload it whole. An empty file that is really a
folder the browser couldn't read is reported, never uploaded as an empty file. A panel shows the whole upload: how much is sent out of the total,
what is left, speed and time left, and how many files are uploaded, already there or not uploaded.

- Uploads go straight to the add-on, not through Home Assistant's Ingress (which is very slow for uploads): on the
  home network to its port 8456 when Home Assistant was opened with its local `http://` address (tens of MB/s),
  otherwise to the **Public address** (e.g. Cloudflare), with a pass that only allows uploads and lasts 12 hours.
  Without either, uploads use Ingress as before.
- Big files travel in 8 MB pieces, several at the same time over separate connections; the NAS puts each piece
  where it belongs and keeps everything that arrived, even of a piece cut half way. A frozen connection only delays
  its own piece. Three files go at once.
- Small files (up to 2 MB) go many at a time: up to 300 of them in one request, so a folder of thousands of tiny
  files (a Mac app, a code project) uploads in seconds.
- A file appears only when every byte has arrived: the NAS checks its exact size first, so a file is never "uploaded"
  half way.
- When the connection drops, only what is missing is sent again, for up to 10 minutes per file. A locked phone or a background tab
  doesn't stop it.
- A file already on the NAS (same name and size) is skipped. A different file with the same name is kept as
  "name (2)": nothing is ever overwritten.
- If the page is closed mid-way, the panel remembers it: choose the same files again (all of them is fine) and the
  upload goes on from where it stopped. Files that didn't make it can be retried in one tap.

## Downloading

**Download** (menu ⋯, or the viewer) gets a secret link valid a few hours that goes straight to the add-on, like
uploads: on the home network when Home Assistant was opened with its local `http://` address, otherwise through the
**Public address**. Downloads of files can be resumed by the browser. A folder downloads as a **.zip** made while it
is sent (stored, not compressed, so it starts at once and stays fast). Videos in the viewer play the same fast way.

**Select** (in *Photos*, *Videos* and *Files*) picks many items at once: tap them one by one, or use **Select all**, a
month, or a range of dates (one date alone means that day). **Download** then gets them in one .zip that keeps their
folders; a single file comes as itself. In *Files*, months and dates pick files by the date the list shows, and
folders are picked by hand or with **Select all**.

The same bar acts on what you picked: **Move** to a folder of My space or Family, add to a **Collection** (an existing
one, or a new album or dossier; folders stay out, collections only take files), mark as **Favorites** (if they all
already are, it removes them) or **Delete**, which sends them to *Recently deleted* with an **Undo**. If one item
fails, for example because that name is already in the folder, the others still go through and you are told how many
failed. *Other files on the disk* are read only, so there you can only download.

Whatever comes back from *Recently deleted*, with **Undo** or later, is again in the collections and favorites it
was in, unless that collection has been deleted in the meantime.

## Memories

On top of **Photos** (your space and Family), **On this day** shows the photos taken around today's date in the
years before, one card per year ("2 years ago · 2 January 2025"); when there are none around today, the same month
in earlier years. A card opens the memory's photos, with:

- **Make the film**: a little film of the memory, like the iPhone's or a reel. It asks two things:
  - the style: **On the beat** cuts from photo to photo in time with the music (NAS Assistant finds the song's beat),
    with a little push on every photo, and puts in the memory's videos too (a few seconds from their middle);
    **Classic** shows the photos only, with slow zooms and soft crossfades. Both put upright photos and videos on a
    blurred copy of themselves and the title on the first photo;
  - the music: four tracks made for NAS Assistant and free to use anywhere (Calm, Cheerful, Moving, Summer; ▶ plays a
    bit of each), or a song of your own from your space or Family (MP3, M4A, WAV, FLAC, OGG…). A song of your own is
    fine for watching at home; for a film you share with a link a NAS Assistant track is better, since sharing
    someone else's song is up to whoever shares it. NAS Assistant says so and leaves the choice to you.

  The film is made in the background (a few minutes on a small server, the page shows how far it is) and kept, so
  the next time it is there at once; a new photo in the memory makes a new film. **Watch the film** plays it full
  screen, **Change style or music** makes it again another way.
- **On the TV**: the film if it is made, otherwise the photos as a slideshow.
- **Keep the film**: copies it into your space (a **Memories** folder, in your language), where it is a video like
  any other: share it with a link, download it, put it in an album.

## Tailscale (recommended, never required)

From outside home NAS Assistant works through its public address (a Cloudflare Tunnel). **Tailscale** is a safer
extra: a private, encrypted road from the family's phones and computers to home, with no 100 MB limit for big files,
free for a family. Administrators see **Safer from outside: Tailscale** on the Home page (**Not now** hides it):

1. **Install Tailscale**: NAS Assistant installs the Tailscale add-on (Home Assistant Community Add-ons) and starts it.
2. Sign in on Tailscale's page in Home Assistant (**Sign in to Tailscale** opens it), with a Google, Apple or
   Microsoft account. This is the one step NAS Assistant can't do for you.
3. On each phone or computer, install the Tailscale app and sign in with the same account.
4. With Tailscale on, the **Computer** page gives the network drive's Tailscale address (`smb://100.x.y.z`): the
   same drive as at home, from anywhere, at full speed. The drive lets in Tailscale's addresses only while Tailscale is
   running on the server.

The public address keeps working; Tailscale can be removed any time from Home Assistant's add-ons.

## Share a link

For someone without Home Assistant (grandparents, a friend, a relative abroad): **Share a link** makes a secret
address that opens a simple page in any browser, with no account and no app. They see the photos as a grid, open
them one by one (swiping on a phone), watch the videos, and download a file or **Download all** as a .zip.

- Where: on an album (**Share a link** at the top), in a file's or folder's **⋯** menu, and in **Select** for the
  photos picked (in Photos, Family photos or a folder).
- **Works for** 1 day, 7 days (the default), 30 days or with no end; optionally **Ask for a password** (give it
  to them separately). After 10 wrong passwords in 10 minutes, that link waits.
- The link shows only what was shared, looked up again every time with its maker's own rights: an album shows what is
  in it now (a photo added later appears too); a folder shows its files and the folders inside, never anything above
  it; picked photos only those. Nothing else of yours, or of anyone else, can be reached with it.
- Photos are shown as big pictures every browser can display (iPhone HEIC too); downloads are the originals.
- On the Home page, **Shared links** lists your active links with how many times each was opened, **copy** and
  **stop** (whoever has a stopped link can't open it anymore). Each person sees and stops their own links.
- The address is the **Public address** (`public_url`, e.g. a Cloudflare Tunnel host to port 8456) when set, so it
  works anywhere; without it, the link works only on the home network, and the page says so.

## Watch on the TV

Photos and videos can be shown on any TV or player Home Assistant knows (Chromecast / Google TV, Samsung, LG,
Apple TV, …: add its integration in Home Assistant first):

- In the viewer, the **TV** button plays the photo or video on the TV you pick (the last one is remembered). From
  then on the TV follows the viewer, like AirPlay: swipe to another photo or video and the TV shows it too, until
  **Stop**. While the TV plays, the sound comes only from the TV.
- Each TV is listed once, with the player that really plays a link on it: **Google Cast**, then **DLNA**, then
  **AirPlay**. Home Assistant often knows a TV two or three times ("TV salotto", "TV salotto 2"): the Samsung, LG
  webOS, Android TV Remote, Bravia or Philips entries only change channels and open apps, so they are left out, and
  so are the players hidden in Home Assistant, and AirPlay speakers (HomePod). A TV known only that way isn't listed: add its *DLNA Digital Media
  Renderer* (or Google Cast) integration in Home Assistant.
- In *Photos*, *Family photos* and in an album, **On the TV** starts a slideshow: photos for a few seconds each,
  videos to the end. A bar at the bottom shows what is playing, with **Stop**.
- Photos are sent as Full HD JPEG, so iPhone HEIC photos show on every TV; each one is ready before the TV asks (in a
  slideshow, the next photo is made while the current one shows). Videos are sent as they are: a TV that
  can't play a format (e.g. HEVC on an older Chromecast) shows nothing for it. An **Apple TV** plays every video
  from the iPhone as it is, at once. Videos filmed with the phone held upright are the exception for Google Cast and
  DLNA: they are stored on their side with a note to turn them, which those TVs ignore, so the TV gets an upright
  Full HD copy. The first time it shows the first frame while the copy is made (about half as long as the video, on a
  small server); the copy is kept next to the thumbnails, so the next time is instant.
- The page hears back as soon as the TV took the file. (With AirPlay, Home Assistant answers only when the video is
  over: NAS Assistant keeps that call open in the background, since closing it would stop the Apple TV.)
- The TV gets a secret link that works for a few hours and **only on the home network**: links coming through a
  tunnel such as Cloudflare are refused. The TV fetches the file from port 8456 of Home Assistant.

## TVs of the house (DLNA)

On the Disks page, **TVs of the house → Turn on** shares the **Family** space with the smart TVs of the home
network (Samsung, LG, Sony, Philips… anything with a DLNA / "Media server" source). The TV finds
**NAS Assistant** among its sources and shows photos, videos and music with the remote, by folder or (photos) by
date. It is read only, and private spaces are never shared: DLNA has no password, so anyone on the home Wi-Fi can
see Family. Off by default.

To be found by the TVs the add-on uses the host network (SSDP on UDP 1900, the media server on port 8200). The web
UI and the API stay on port 8456, and other add-ons still reach it by its hostname (e.g. a Cloudflare Tunnel
pointing to `http://<add-on hostname>:8456`).

## Other files on the disk

A disk often holds more than NAS Assistant's folders: music, old photos, documents copied there over the years.
Administrators find them in **Other files on the disk** (sidebar, under System), for the NAS disk and the
extra-storage disk, also from outside home:

- Browse folders, preview photos and videos, open and download files.
- **Copy to…** puts a file or a whole folder into *My space* or *Family*, where it gets the usual privacy, the
  gallery and the nightly backup. Big folders copy in the background; a message says when it's done.
- It is **read only**: nothing on the disk is renamed, moved or deleted from here. NAS Assistant's own folders and
  system folders (`$RECYCLE.BIN`, `System Volume Information`, `.Trashes`, …) are not shown.

## Cleanup: duplicates and similar photos

**Cleanup** looks through your space (or Family) for files that only take room:

- **Duplicates**: files with exactly the same content, whatever their names or folders ("IMG_0001.jpg" and
  "IMG_0001 copy.jpg", the same PDF saved twice). The oldest copy is kept by default; the others are already ticked.
- **Similar photos**: the same shot saved again smaller (WhatsApp, a resize), or nearly identical shots of a burst.
  Nothing is ticked: you choose which to drop; the biggest copy is shown first.

Ticked files go to **Recently deleted**, where they can be restored; nothing is deleted for good from here. The first
search reads a little of every file of the same size and makes a thumbnail of each photo, so on a big library it can
take a while; later searches only read what changed.

## Disk health

Every 6 hours NAS Assistant reads each disk's SMART data: the overall verdict, temperature, hours on, and the
counters that grow before a failure (replaced, unreadable and lost sectors; wear and media errors on SSDs). The Disks
page shows it next to each disk (**Check the disks' health now** reads it at once). Some USB enclosures don't pass
SMART on: their health shows as unknown, never as good.

### Alerts on the phone

Two things are worth knowing even with NAS Assistant closed: **a disk that may be failing** (its health turns to
"needs attention" or "may be failing") and **a backup that didn't work** (it failed, the backup disk wasn't connected
at night, or no backup has worked for 3 days). Each one goes out once, when it starts, and in Home Assistant's language:

- a push on the phones with the Home Assistant app (tapping it opens NAS Assistant; a failing disk is sent as urgent);
- a Home Assistant notification, which goes away by itself when the problem is over (a disk fine again, a backup done);
- a banner at the top of NAS Assistant for administrators, with **See** and **Got it**.

On the Disks page, **Alerts on the phone** lists every device with the Home Assistant app. At first the phones get
the alerts, not tablets, computers and TVs (told apart by their name, e.g. "iPad", "Mac", "TV"): tick or untick
any of them, and **Send a test** checks that one receives them.

## Plug and play

NAS Assistant watches disks being plugged in and out:

- **A disk it already knows comes back** (the backup or extra-storage disk, or the NAS disk): it takes its role back
  on its own. NAS Assistant restarts for a few seconds, which Home Assistant needs to grant access to a disk.
  An old NAS disk plugged in while another NAS disk is working joins it as extra storage, so its files show again.
  A Home Assistant notification says it is back. While it is unplugged, the Disks page keeps listing it as
  **Not connected**, so its files are never "lost": plugging it in is all there is to do.
- A disk connected at USB 2 speed works normally; the Disks page only mentions that a faster port exists.
- **A disk in use is unplugged without Eject**: it is unmounted and its role remembered for when it comes back. For
  the NAS disk the NAS pauses. Unplugging while files are being written can damage them: use **Eject** when you can.
- **A new disk is plugged in**: nothing is decided for you. A Home Assistant notification and a banner in NAS Assistant
  ask what to use it for (backup or extra storage, from the Disks page).
- **A new disk in place of the NAS disk** (the NAS disk was taken away, another one put in): the new disk becomes the
  NAS disk on its own, as it is: only a "NAS Assistant" folder is added to it. If the old disk comes back, it joins as
  extra storage and its files show again. A brand new disk with no filesystem is only offered: preparing it erases it,
  so it waits for your confirmation.
- **Unplugged while NAS Assistant or Home Assistant is off**: NAS Assistant still starts. Home Assistant refuses to
  start an add-on whose options name a disk that isn't there, so NAS Assistant takes its disks out of the options when
  it stops and gives back, when it starts, those that are plugged in (it then restarts once, a few seconds:
  Home Assistant grants a disk only when the add-on starts). The disks themselves stay chosen: one that comes back is used again on its own.
- **Changing the NAS disk** yourself: while no NAS disk is connected, the start page lists the other disks with
  **Use as the NAS disk**, used as they are. The old disk's files come back when you switch back to it.
- Every disk has one role: a disk in use as extra storage or for backups is never taken as the NAS disk.

Nothing is ever formatted automatically.

## Backup to a second disk

Plug in a second disk and pick it with **Use for backups** on the Disks page: the Backup card on the Home page
takes you there with **Choose the backup disk**, and a disk plugged in while the page is open shows up by itself.
(Choosing its partition in **Backup disk** in the Configuration tab, then saving and restarting, works too.) The
Backup card unlocks:

- Every night at **Backup time** (default 03:00) the NAS disk is copied to the backup disk. Only what changed is copied.
  If Home Assistant was off at that time, the backup runs a few minutes after the add-on starts.
- Nothing is lost between backups: when a file is changed or deleted, its previous copy is kept for
  **Keep old versions** days (default 30) in `NAS Assistant Backup/versions/<date>/`.
- The latest copy of everything is in `NAS Assistant Backup/current/`, readable on any computer.
- The backup disk is used as is and never formatted: nothing outside its `NAS Assistant Backup` folder is touched.
- Administrators can start a backup at any time with **Back up now**.
- **Previous versions**, like Time Machine: in a file's **⋯** menu, **Previous versions** lists how the file was
  each time a backup replaced it (kept **Keep old versions** days), and tonight's copy if it changed since. **Restore**
  puts one back (the file of now goes to Recently deleted, so it can come back too), **Copy** puts it next to it with
  the date in its name, **Download** saves it. Each person sees only the versions of their own files and Family's.
  Without a backup disk the dialog says how to add one.
- **The backup is checked**: after every good backup, 20 files picked at random (at most 2 GB) are read back from the
  backup disk and compared byte for byte with the originals. The Backup card says "Checked … : 20 files read back, the
  same as the originals". A copy that differs (a backup disk starting to fail: the nightly backup can't see it, as size
  and date are the same) is copied again, and an alert goes to the phones. **Check the backup now** does it at once.
- If a backup fails, the backup disk isn't connected at night, or none has worked for 3 days, an alert goes to the
  phones (see *Alerts on the phone*).

Not copied: thumbnails (rebuilt automatically), Recently deleted, uploads still in progress.
Use two different physical disks: two partitions of the same disk don't protect from a disk failure.

## Security

Home Assistant rates NAS Assistant **5 out of 8**. What it is allowed to do, and why:

| Permission | Why |
|---|---|
| Its own AppArmor profile (`apparmor.txt`) | The add-on may mount only its own disks (on `/nas`, `/backup`, `/storage`) and the read-only Immich folders, write only there, in `/data` and in temporary files, and run only the programs it ships with. |
| `SYS_ADMIN` | Mounting and unmounting the disks. |
| `SYS_RAWIO` | Disk health (SMART), only on the disks listed in `smart_devices`. |
| Disks chosen in the options | Home Assistant gives the add-on only the disks picked for it (from the Disks page or the Configuration tab), never the system disk. Protection mode stays on; there is no full hardware access. |
| Host network | Smart TVs find the media server only on the home network (DLNA). |
| Supervisor *manager* role | Installing and setting up Postgres and Immich, only when an administrator presses **Install Immich**. |
| Home Assistant login (Ingress) | No separate accounts: every page and file request is checked against the Home Assistant user. |

Each of the last two permissions costs one point of the rating; without them the TVs and the one-button Immich setup
would not work.

## Phone backup with Immich

The easiest way to back up an iPhone or an Android phone: the free **Immich** app, from the App Store or Google
Play. It sends every new photo and video in the background, on its own. NAS Assistant installs Immich for you, makes
an account for each person and puts their photos in their own space.

**Install it** (a Home Assistant administrator, once): on the Home page, **Phone backup → Install Immich**.
NAS Assistant adds the [alexbelgium repository](https://github.com/alexbelgium/hassio-addons) to the add-on store,
installs the **Postgres** and **Immich** add-ons, sets them up with passwords of their own and starts them. It
takes a few minutes (about 2 GB to download); the card shows each step, and you can leave the page meanwhile.

- **Search and faces** (on by default with 6 GB of memory or more): Immich finds photos by what is in them and
  groups people's faces. It needs memory: with less than 8 GB, or with Frigate and other heavy add-ons on the same
  machine, leave it off. Without it, the lighter Immich add-on (no machine learning) is installed.
- Immich needs the NAS disk formatted as **ext4** or **exFAT**. NTFS isn't offered: the disk is used by two
  add-ons at once, and that isn't safe with NTFS.
- An Immich add-on you already installed yourself is never changed, nor are its photos moved.

**Turn it on for you** (each person): **Phone backup → Turn on for me**. A guide shows four steps on the phone:

1. Scan the code with the phone camera: it opens the Immich app in the App Store or Google Play.
2. In Immich type the server address shown (e.g. `http://192.168.1.10:8181`, the phone on the home Wi-Fi).
3. Log in with the email and password shown. Copy the password: it is shown once. **New password** makes another.
4. Tap the cloud at the top of Immich, choose the albums to back up and turn backup on.

The page ticks off the last steps by itself: *Phone connected* when the app logs in, then *All set* with how many
photos and videos already arrived. From then on the card leaves the Home page: it is in the menu, under **System →
Phone backup**, where **Connect another phone** adds a new phone or an iPad to the same account. (If Immich stops
answering, the card comes back to the Home page, so it is seen.)

**Where the photos go.** Immich files them by year and month, and they appear in the **Immich** folder of your
space (`Immich/2026/12/IMG_0001.HEIC`), so they are in your Photos, your collections and the nightly backup like
everything else. That folder is **read only** in NAS Assistant (no renaming, moving or new files there, or Immich
would lose track of them), but its photos are deleted like any other file: NAS Assistant asks Immich to put them in
Immich's own trash, as if they had been deleted in the app. They show in **Recently deleted** with everything else,
where they can be restored or deleted for good; photos deleted in the Immich app show there too. A Live Photo goes
with its short video. A file of that folder Immich doesn't know is never deleted. For accounts made before 1.2.14, the
first delete links the account once: it makes a new Immich password (the phone stays logged in; make a new one in
**Phone backup** whenever needed). Copy a photo elsewhere if you want to keep it in another folder.

**People and search, in Photos.** With search and faces on, Immich reads every photo of the Immich folder, and
**Photos** shows what it found: a search field ("beach", "Christmas tree", "dog on the sofa": what the photo
shows, or a file name, also outside the Immich folder) and, in the row of filters, **People**: the faces Immich
found, on a page of their own, so the photos stay first. Tap a face for their photos; name a person or hide them (their photos stay). It's the same as in the Immich app, without opening
it, and each person sees only their own photos and people. Accounts linked before 1.2.30 link once more to show
people (it makes a new Immich password, as above); search works right away.
Two faces that are the same person become one: on a person, **Merge with…** and pick the other faces; or give
a face a name someone already has, and NAS Assistant asks whether it is the same person (**Yes, merge them** /
**No, someone else**). All the photos stay, in Immich too. Accounts linked before merging was possible link once
more the first time.
A blurry face in the circle: on the person, **Choose the face photo**, then tap one of their photos where the
face is sharp.

**How it works.** Everything Immich keeps is in the hidden `.immich` folder at the top of the NAS disk, and only
that folder is given to Immich (its `localdisks` option): the rest of the disk stays out of its sight. Immich's
database lives in the Postgres add-on, and Immich keeps a copy of it every night in `.immich/backups`, which the
nightly backup copies too. The Immich administrator account belongs to NAS Assistant; its key is kept in the
add-on's `/data`. Installing add-ons takes the Supervisor's *manager* role: NAS Assistant uses it only when an
administrator presses **Install Immich**.

**Away from home**: the Immich app can switch address by itself. In its settings add the home address for the
home Wi-Fi and, for outside, an address that reaches port 8181 of Home Assistant: Tailscale is the simplest
(`http://<Tailscale name of Home Assistant>:8181`).

### Faces and search on all photos

By default Immich finds faces and searches only in the photos it has itself (the phone backup). An administrator can
turn on **Faces and search on all photos, not only the phone's** (Phone backup → Immich, with search and faces on):
Immich then also reads the photos and videos in everyone's own space, and each person sees their own faces there too.

Immich never gets the photos' own folders, so nothing it does can delete or change a photo: NAS Assistant keeps, for
each person, a folder of **hard links** to their photos (`.immich_photos/<user>` on the NAS disk) and gives Immich only
that. A hard link is the same file under a second name, taking no space: if someone deletes a photo in the Immich app
and its trash empties, only the link goes; the .xmp files Immich writes land next to the links. NAS Assistant only makes
and removes links there (every 20 minutes, following new, moved and deleted photos) and never copies a photo. Each
person's links are their own Immich library (named "NAS Assistant"), so nobody sees anyone else's faces.

Hard links need a NAS disk formatted as **ext4** (exFAT can't make them): on another disk the switch stays off and says
so. A disk NAS Assistant prepares (Initialize, Move the NAS here) is ext4. Turning it off removes the libraries from
Immich and the links; the photos stay as they are.

## Phones: other ways to upload

Web pages can't upload in the background on phones: the browser pauses them as soon as the screen locks.

**With the Home Assistant app only**: open NAS Assistant from its sidebar and upload as usual. The screen stays on
while uploading (where the phone allows it); if you leave the app, the upload pauses and continues by itself from
where it stopped when you come back. For automatic camera-roll backup use Immich (above).

**With the NAS Assistant app (beta, not in the stores)**: on the Home page open
**iPhone and devices → NAS Assistant app (beta)** and scan the QR code with the app. The code works once and for
10 minutes only; the key it is exchanged for goes straight into the phone's secure storage and never appears on
screen. Each phone can be disconnected from the same card.

**Code for app store review** (administrators, same card): Apple and Google reviewers can't reach your home, so
this code works through the **Public address**, many times, for 60 days. It belongs to a separate `App Review` user
whose phones can only upload to its own folder, never to anyone's space or to the family folder. Keep the code when
it is shown: only one exists, and it is not shown again. **End the code** after the review: that also disconnects
the phones paired with it. Then you can delete the `users/app-review` folder from the disk.

**Without the app (iPhone, advanced)**: an **iOS Shortcut** keeps going in the background:

1. On the Home page open **iPhone and devices → iOS Shortcut (advanced)**. You get an address and a key
   for that device (the key only allows uploads into your space; disconnect the device any time).
2. Build the Shortcut following the steps shown there: *Repeat with Each* → *Get Contents of URL*
   (POST, header `Authorization`, Form body with a File field named `file`).
3. Use it from the Share menu of Photos or Files, or from an Automation (e.g. "when the charger is connected",
   with *Find Photos* added in the last day) for a nightly camera-roll backup.

Photos and videos go to `Photos/<year>/<month>` of the day they were taken; other files to `Uploads`
(folder names follow the phone's language). A file that is already there is skipped, so sending the same photos
twice costs nothing.

**Which address the phone uses**

| Your setup | Address | Notes |
|---|---|---|
| Any (at home) | `http://homeassistant.local:8456` | Works with no setup on the home Wi-Fi. Best for the overnight automation and large videos. |
| Cloudflared add-on | your own host, e.g. `https://nas.example.com` | In the Cloudflared add-on add an *additional host* with service `http://<NAS Assistant hostname>:8456` (shown on this add-on's Info page), then set **Public address** here. Cloudflare limits each request to 100 MB: send larger videos at home. |
| Tailscale add-on | `http://<Tailscale name of Home Assistant>:8456` | Private, encrypted, no size limit; needs the Tailscale app on the phone. |
| Home Assistant Cloud (Nabu Casa) only | home address | Nabu Casa forwards Home Assistant itself, not add-on ports, so Shortcuts can't reach NAS Assistant through it. The overnight automation at home still backs up everything; the upcoming mobile app will log in through Home Assistant and also work via Nabu Casa. |

## From the computer (Finder, Windows, Files app)

NAS Assistant works as a network drive, like a NAS, without the Samba share add-on. Each person turns it
on for themselves in **Computer** (in the menu, under System): they get a user name and a password, shown
once (their Home Assistant password can't be used for this). **New password** replaces it on every computer;
**Turn off** stops it.

- **At home, Mac**: in the Finder, "NAS Assistant" is under Network (or Locations). Press **Connect As…**,
  type the name and password and tick Remember. Or Go → Connect to Server, `smb://<Home Assistant's address>`.
- **Windows**: in File Explorer type `\\<Home Assistant's address>`.
- **iPhone and iPad**: Files app → ⋯ → Connect to Server → `smb://<Home Assistant's address>`.
- **Away from home, Mac**: Finder → Go → Connect to Server → `https://<public address>/dav/`, with the same
  name and password (needs the **Public address** option, see below). Through Cloudflare a single upload can't
  be over 100 MB: upload bigger files from the NAS Assistant page, which sends them in pieces. Downloading
  works for any file.

Each person sees two folders: their own space and Family (named as the **Shared folder name** option).
Nobody sees another person's space. The Immich folder is read only, and what is deleted from a computer
goes to Recently deleted, as from the page. At home the computer sees the files of the NAS disk; files kept
on an extra-storage disk show in the page.

At home this is SMB, served inside NAS Assistant (Samba's server) and announced with Bonjour; it answers
only on the home network. Only one program can use the SMB port: while the Samba share add-on runs, the
Computer page says so and NAS Assistant waits, then starts by itself once Samba share is stopped.

## Using it

- **Home**: an iCloud-style welcome page with your storage, latest photos, recent files, what the family
  shared lately, your favorites and Recently deleted. Tap any card to open it.
- **Photos**: a timeline by month. Uploads from the gallery go to `Photos/<year>/<month>`.
- **Files**: folders and files of your private space, as a list, icons or a grid (buttons at the top right).
- **Sort** (button at the top) by name, size, date added (when the file arrived on the NAS) or date created (for
  photos and videos, when they were shot), either way round. It applies to every list (files, types, favorites,
  albums and dossiers, other files on the disk) and is remembered on each device.
- **Folder sizes**: each folder shows how much it holds, everything inside it at any depth, and how many files.
  Sorting by size puts the biggest folders first.
- **Family photos / Shared files**: the same, shared with every Home Assistant user.
- Drag and drop files anywhere, or press **Upload**. Large files are sent in pieces and resume by themselves
  if the connection drops.
- **Filter by type** in Files: Photos, Videos, Music, Documents, Archives, Other. Each filter lists the files of that
  type from the whole space, with the folder they are in.
- **Rename** from the ⋯ menu (right-click on a computer, long press on a phone), or with the pencil in the photo viewer:
  the name becomes editable in place with the extension left out of the selection. Enter saves, Esc cancels.
- **Move** from the same menu, or drag a file onto a folder or onto the path at the top. Moving works between
  My space and Family too, and is instant: nothing is copied.
- **Collections**: albums for photos and dossiers for documents (a trip, a house purchase, a project). A collection
  only groups files: they stay where they are, can be in several collections, and follow renames and moves.
  Add files from the ⋯ menu (*Add to collection…*) or from the photo viewer; removing one from a collection never
  deletes it. A collection is personal, or shared with the family (shared ones only take files from Family, so
  nobody sees someone else's private files).
- **Favorites**: tap the heart in the photo viewer (or press `.`), or choose **Add to Favorites** from the ⋯ menu
  of any file or folder. The **Favorites** filter in Photos and in Files lists them. Favorites are personal, also in
  Family, and follow items when they are renamed or moved.
- **Recently deleted**: deleted items go here, with **Undo** right after deleting. From there you can **Restore** an item
  to where it was (its folders are recreated if needed) or **Delete forever**, one item or the whole trash.
  Items are erased for good after 30 days; change it with the `trash_days` option (0 = never).
  Each person has their own Recently deleted, also for items deleted from Family.

Each family member just needs a Home Assistant user: there are no other accounts.
Home Assistant admins cannot browse other users' private files from the interface.

## Where files are on the disk

```
users/<Home Assistant user id>/   private spaces
family/                           shared with everyone
.trash/                           deleted items
.nas_assistant/                   thumbnails, photo index, collections, favorites and a copy of the settings
.immich/                          Immich's own files, when it is installed (only this folder is given to Immich)
```

Each person's Immich photos are in `.immich/library/<Home Assistant user id>/` and show up as the `Immich`
folder of their space.

The Immich accounts and keys and the phones paired with a Shortcut live in the add-on's own data, and a copy
is kept in `.nas_assistant/settings/` (readable only by NAS Assistant). If NAS Assistant is installed again,
or the disk is used by another NAS Assistant add-on, they come back by themselves: Immich, phone backup and
the Shortcuts keep working without setting them up again. Only one NAS Assistant can run at a time.

## Options

| Option | Description |
|---|---|
| `device` | Partition of the NAS disk. Recommended, works with protection mode on. |
| `disk` | UUID or label of the NAS disk (advanced). |
| `family_folder_name` | Name of the shared folder. |
| `backup_device` | Optional disk for nightly backups (set it from the Disks page). |
| `storage_device` | Optional disk used as extra storage (set it from the Disks page). |
| `move_device` | Only while the NAS moves to another disk (set and removed by **Move the NAS here**). |
| `backup_time` | When the nightly backup runs (HH:MM). |
| `backup_keep_days` | Days previous versions of changed or deleted files are kept. |
| `public_url` | Address of NAS Assistant from outside home (e.g. a Cloudflare Tunnel host), shown when you connect a phone. |
| `trash_days` | Days an item stays in Recently deleted before it is erased for good (0 = never). |
| `log_level` | Log detail. |
| `dlna` | Share the Family space with the TVs of the house (also from the Disks page). |

Port `8456` is used by the mobile apps (coming soon) on your home network or through Tailscale.

## Help

Questions and bug reports: <https://github.com/ovlas/nas-assistant/issues>
