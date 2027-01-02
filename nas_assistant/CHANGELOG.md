# Changelog

## 1.2.50

Security: Home Assistant now rates NAS Assistant 5 out of 8 (was 1).

- **Films on the beat**, like a reel: making a memory's film now asks how. **On the beat** cuts from photo to photo in time with the music (NAS Assistant finds the song's beat), with a little push on every photo, and puts in the memory's videos too (a few seconds from their middle, upright ones on a blurred copy of themselves). **Classic** is the film as before: slow zooms and soft crossfades. The music: four tracks made for NAS Assistant, free to use anywhere (Calm, Cheerful, Moving, Summer; ▶ plays a bit of each), or **a song of your own** from your space or Family. With your own song a line says it is fine for watching at home, and that for a film shared with a link a NAS Assistant track is better: the choice stays yours. **Change style or music** on a film makes it again another way
- **Faces and search on all photos**, not only the phone's (administrators, in the Immich card): Immich also reads the photos in everyone's space, through hard links kept by NAS Assistant, never the photos' own folders, so nothing done in Immich can delete or change a photo. Each person's photos are their own Immich library. Needs a NAS disk formatted as ext4; on exFAT the switch stays off and says why
- Every message, question and text box is now a glass sheet, like Apple's Liquid Glass (frosted, a light rim, the page softly blurred behind), instead of the browser's grey boxes; questions that delete, erase or stop something have a red button and a red sign, errors an orange one. Every dialog of the app and the little bar at the bottom got the same glass look, in light and dark
- **Tailscale**, recommended to administrators on the Home page, never required: on a yes NAS Assistant installs the Tailscale add-on and starts it, says how to sign in (the one step left) and how to add phones and computers. With Tailscale on, the Computer page gives the network drive's Tailscale address, the same drive as at home from anywhere
- Before erasing a disk whose filesystem the NAS can't use (a Mac's, FAT32…), the dialog now says plainly that there are probably files on it and to copy them first
- **Memories**: on top of Photos, "On this day" shows the photos of this day in the years before, one card per year (or this month, years ago). A memory can become a little **film**, like the iPhone's: slow zooms, soft crossfades, upright photos on a blurred copy of themselves, the title on the first photo and calm piano music made for NAS Assistant. It is made in the background and kept; watch it full screen, put it **on the TV**, or **keep** it in your space (Memories folder) to share it
- The sidebar icon is now a NAS (mdi:nas): a house alone didn't say it was the NAS
- **Previous versions** of a file, like Time Machine: in a file's ⋯ menu, how it was each time the nightly backup replaced it. Restore puts one back (the file of now goes to Recently deleted), Copy puts it next to it, or Download. Needs a backup disk; without one the dialog says how
- Faces and search for everyone: someone who doesn't have Immich yet sees, in Photos, "Faces and search" with **Turn on** (to Phone backup), instead of nothing
- In Home Assistant's sidebar NAS Assistant shows a house, like its icon, instead of a hard disk (the sidebar takes only Material Design Icons)
- **Share a link**: photos, an album, a folder or a file for someone without Home Assistant. The link opens a simple page in any browser, with no account: the photos as a grid, a viewer (swipe on a phone), videos, and downloads (one file, or everything as a .zip). It works for 1, 7 or 30 days or with no end, and can ask for a password. It shows only what was shared, looked up again each time with its maker's rights (an album shows what is in it now; a folder never what is above it). On an album, in the ⋯ menu of files and folders, and for the photos picked with Select. The Home page lists your links with how many times each was opened, to copy or stop them. Through the public address when set, so it works anywhere
- On the TV, much faster: with an Apple TV the page waited for Home Assistant, which answers an AirPlay "play" only when the video is over, so after 20 seconds it gave up (and the Apple TV stopped). Now the page hears back at once and the call stays open in the background. An Apple TV also gets videos filmed upright as they are, at once, instead of waiting for an upright copy (it turns them itself). Photos are made ready before the TV asks (in a slideshow, the next one while the current one shows); upright copies for Google Cast are made about twice as fast; the list of TVs is quicker and no longer shows AirPlay speakers (HomePod)
- The backup is checked: after every good backup, 20 files picked at random are read back from the backup disk and compared byte for byte with the originals. The Backup card shows a green "Checked yesterday at 03:12: 20 files read back, the same as the originals"; a copy that differs is copied again and an alert goes to the phones (the backup disk may be failing). **Check the backup now** on the card does it at once
- Alerts on the phone: a disk that may be failing (its health gets worse) or a backup that didn't work (it failed, the backup disk wasn't connected at night, or none has worked for 3 days) reaches the phones with the Home Assistant app as a push (tapping it opens NAS Assistant), the Home Assistant notifications, and a banner for administrators in NAS Assistant. Once per problem, not at every check or restart; it goes away by itself when the problem is over. In Home Assistant's language. Disks page: **Alerts on the phone** chooses which devices get them (at first every phone, not the tablets, computers and TVs that also have the Home Assistant app) and sends a test
- **Move the NAS here**, on the Disks page, next to *Use for backups* and *Use as extra storage*: the NAS moves to a bigger disk with everything on it (every person's space, Family, Recently deleted, Immich's photos). It copies while the NAS keeps working, pauses for a minute at the end, checks every file and restarts from the new disk; if anything goes wrong it goes on from the old disk. The old disk is never erased, only its serial (UUID) changes so Immich follows the new disk. Afterwards: keep the old disk as a copy, or erase it (checked first, and a typed confirmation) and use it for backups or as extra storage
- Photos first: the big row of faces leaves the top of Photos. **People** is a small button in the row of filters (All, Favorites, People), with three little faces and how many; it opens a page of its own with every face, and from a person **People** goes back there
- A sharper face for a person: on a person, **Choose the face photo**, then tap one of their photos where the face is sharp; the circle comes from that photo from then on (in Immich too)
- People in Photos: two faces of the same person become one. On a person, **Merge with…** shows the other faces to pick; and giving a face a name someone already has ("Selene" when there is a Selene) asks right away "Selene is already there: is it the same person?", **Yes, merge them** or **No, someone else**. In Immich too; all the photos stay. Accounts linked before this version link once more the first time (one confirm)
- People and search in Photos, from Immich's machine learning, without opening the Immich app: a search field finds photos by what they show ("spiaggia", "Natale", "cane") and files by name, and a row of faces shows the people Immich found: tap one for their photos, give them a name, or hide them. Results are the gallery's own photos (viewer, TV, favorites and deleting work as usual). Each person sees only their own people and photos: everything goes with their own Immich key, never the administrator's. Keys made before can't see people: linking once more makes a new key (the old one is deleted in Immich); search works right away. With search and faces off, one line says so
- Network drive: the Mac connected but showed "Connection failed": the list of shared folders it asks for first comes from Samba's helper programs, which the add-on's AppArmor profile didn't let run. Now allowed; the server also runs in a session of its own, and each person sees the shared folders listed (their own, Family, and the names of the others, which stay closed)
- Network drive: what the server says (refused logins, errors; with the "debug" log level, every request of a computer) goes in the add-on's log, and a few seconds after it starts NAS Assistant checks that it really answers, at home and on the home address
- From the computer, like a network drive: a new **Computer** page (menu, System) gives each person a user name and a password. At home the Mac's Finder sees "NAS Assistant" under Network by itself (SMB, served inside NAS Assistant and announced with Bonjour, no Samba share add-on), and so do Windows and the Files app of iPhone and iPad. Away from home the same folders open in the Finder at the public address, `/dav/` (WebDAV), with the same name and password. Each person sees their own space and Family, never someone else's; the Immich folder is read only; what is deleted from a computer goes to Recently deleted. If the Samba share add-on is on (same port), the page says so and NAS Assistant starts by itself once it is stopped
- The settings that belong with the files (the Immich accounts and keys, the phones paired with a Shortcut) are also copied to the NAS disk, in `.nas_assistant/settings`. A NAS Assistant installed again, or the other NAS Assistant add-on on the same disk, gets them back by itself at start: Immich photos, phone backup and deleting from Immich keep working without linking Immich again. A copy that works is never replaced by settings without keys
- On the phone the big profile card at the top of Home is gone: the round photo and the name sit at the top left, with the free space under the name and a small ring that shows how full the disk is, like the battery widget of an iPhone (orange from 85%, red from 95%). Photos and the rest show up at once. The Home Assistant button moves to the top right, in the same row. On a computer Home stays as it was
- New icon: the house is in Home Assistant blue (#18BCF2, as Home Assistant and Music Assistant use, it was a duller blue) and has the same outline as Music Assistant's. The disk lies flat in the lower part of the house, as Music Assistant's letters do, so the house reads wide and low like the rest of the family
- With Immich on, the "iPhone and devices" card (the NAS Assistant app and the iOS Shortcut) leaves the home page: it is at the bottom of Phone backup, under "Other ways, without Immich", with the devices paired that way
- iPhone, inside the Home Assistant app: no more empty space above the first card and below the menu bar, and the Home Assistant button no longer covers the corner of the first card (the room for the notch and the home bar was kept twice: Home Assistant already keeps it)
- Backup card without a backup disk: "Choose the backup disk" opens the Disks page instead of the add-on's configuration. There, with no disk to choose yet, a note says to plug one in, and the disk shows up by itself as soon as it is connected, with "Use for backups"
- On phones the menu bar at the bottom has bigger buttons, further apart, and scrolls sideways: every page has its button (Collections, Recently deleted, Family videos and Disks too). The next button peeks out and the edge fades where there is more, and the page you are on is brought into view
- Watch on the TV: started from the viewer, the TV follows it, like AirPlay: swipe to the next photo or video on the phone or the Mac and the TV shows it too, until Stop
- While the TV plays, the sound comes only from the TV: the video on the page stays still and silent
- Videos filmed with the iPhone held upright show upright on the TV (Chromecast ignored the note to turn them): the TV shows the first frame at once, then an upright copy, made once and kept
- TV list: a TV Home Assistant knows as two devices ("TV camera padronale" and "TV camera padronale 2") shows once, with the player that plays; audio-only players (Music Assistant, Sonos…) are left out; other integrations show their name
- Phone backup: once the phone is connected and photos are in, its card leaves the home page for the menu, under System ("Phone backup"), where another phone can be connected; a note says where it went. While Immich isn't answering, the card is back on the home page
- Phone backup: once a phone is logged in to Immich, the button says "Connect another phone" (for a new phone or an iPad), and so does the guide
- One Delete for every file: the photos and videos of the Immich folder can be deleted like any other file (one at a time, in a selection mixed with other files, from the viewer or the clean-up). NAS Assistant asks Immich to put them in Immich's own trash, as if they had been deleted in the app, so Immich never loses track of them
- Recently deleted shows Immich's trash too, with Restore, Delete forever and Empty trash; photos deleted in the Immich app show there as well, and the ones restored in the app show again in the folder. A Live Photo goes with its short video
- A file of the Immich folder that Immich doesn't know is never deleted; the Immich folder itself and its folders can't be deleted. Accounts made before are linked once on the first delete (a new Immich password: the phone stays logged in)
- Watch on the TV: each TV is listed once, with the player that really plays a photo or video on it (Google Cast, DLNA or AirPlay). The remote-control integrations (Samsung, LG webOS, Android TV Remote, Bravia, Philips…), which did nothing with a photo, and the players hidden in Home Assistant are left out; a Home Assistant that doesn't answer in time is reported instead of a server error
- Phone backup from outside home, for houses with the Cloudflared add-on: NAS Assistant adds foto.<their domain> to their tunnel (or says what to add on Cloudflare's site), and the phone guide shows both addresses for the Immich app's automatic switch
- Immich setup: a running Immich restarts with the new settings (it kept the old database password); only its log since that start is read
- Phone backup: a "Search and faces" switch, to turn them on or off at any time (the full Immich comes in place of the light one when needed: photos, accounts and albums stay)
- Immich setup: a Postgres installed again always gets a password of its own; when Postgres kept an old database with another password, the card says so instead of waiting
- Immich already installed: "Let NAS Assistant manage it" takes charge of it, after a warning (photos it kept elsewhere stay there)
- Immich setup: Postgres and Immich are remembered as NAS Assistant's own before they install, so trying again after an interrupted install goes on (it used to say "Immich is already installed and keeps its photos elsewhere")
- The "back to Home Assistant" buttons show Home Assistant's own icon, served by Home Assistant
- Immich install: no more "Job does not exist" once the add-on store has finished (it forgets finished jobs)
- Home Assistant's own disk is never used as the NAS disk, even if chosen in the Configuration tab
- Disks mount with the classic mount call: under AppArmor the newer one failed with "already mounted or mount point busy"
- The small service partition a Mac or Windows adds (EFI, Microsoft reserved…) is never offered as a disk
- NAS disk set to the wrong partition: the setup screen says why it didn't open, and the right partition of the same disk can take its place
- Disks page: while there is no NAS disk, a new disk offers "Use as the NAS disk" first
- No NAS disk yet: the menu leads back to the setup screen instead of "Couldn't load the home page"
- Setup screen: "Refresh list" keeps the list with "Use as the NAS disk", not the old manual instructions
- A disk not given to NAS Assistant yet is noted once in the log, not at every check
- Its own AppArmor profile: it may mount only its own disks, on its own folders, and write only there and in its settings
- No full hardware access: Home Assistant gives the add-on only the disks chosen for it, with protection mode on
  (as the Disks page already did). The old disk list for protection mode off is gone
- A Security section in the documentation: each permission and why it is needed

## 1.1.0

Phone backup with Immich.

- **Phone backup** card: one button installs and sets up Immich (the alexbelgium Postgres and Immich add-ons), with
  passwords of its own, keeping everything on the NAS disk in its `.immich` folder
- **Turn on for me**: an Immich account for each Home Assistant user. Their photos land in the **Immich** folder of
  their space (read only), so they are in Photos, collections and the nightly backup
- A step-by-step guide for the phone: a QR code opens the Immich app in the App Store or Google Play, then the
  server address, email and password to copy; it ticks itself off when the phone logs in and the first photos arrive
- Search and faces on or off at install time, by the memory of the machine
- The add-on now has the Supervisor's *manager* role, used only to install and set up Immich
- The iPhone and devices card points to Immich for automatic backup; the NAS Assistant app is marked as beta

## 1.0.0

First stable release.

- Pictures that can't be decoded show no thumbnail instead of causing a server error
- This changelog, and a clear note in the README about the permissions the add-on asks for

## 0.33.0

- Act on what you picked: move, add to a collection, favorite or delete, next to download
- What comes back from Recently deleted is again in the collections and favorites it was in

## 0.32

- Select many files and photos (all, by month, by date) and download them in one .zip
- On phones the Select button shows its label

## 0.31

- Videos in the sidebar, for your space and the family
- A long-lived code for app store reviewers

## 0.30

- Disks come and go freely: an unplugged disk stays chosen and is taken back when it returns
- Folder sizes
- An unreadable disk is never treated as blank
- Eject pauses the TV media server on its own

## 0.26 to 0.29

- Cleanup: find duplicates and similar photos
- Small files upload hundreds at a time
- Disk health (SMART) with warnings
- A gallery of tens of thousands of photos opens at once

## 0.20 to 0.25

- Watch on the TV: photos, videos and slideshows
- TVs of the house: a DLNA media server for Family
- Uploads that don't give up, with an upload panel, and folders up and down
- Security fixes and automated tests
- Sort every list by name, size, date added or date created

## 0.14 to 0.19

- Disks page, a second disk as backup or extra storage, and a storage pool
- Collections and safe eject
- Disk plug and play
- Other files on the disk

## 0.9 to 0.13

- iCloud-style welcome page
- Nightly backup to a second disk
- Background uploads from the iPhone, and pairing phones with a one-time QR code

## 0.1 to 0.7

- First version of the add-on, with a guided disk setup
- Photo gallery and Apple-style look
- Files by type, rename and move
- Works with protection mode on
- Multilingual UI and Recently deleted
