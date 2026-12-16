# BlendBrowser

**A real web browser inside Blender.** Docs, forums, references and YouTube tutorials, right next to your work, with no switching windows.

Pick **Browser** as any area's editor type, the same way you'd pick the Shader Editor, and a real Chrome (or Edge) appears in that area, with its normal tabs and address bar. It's the actual browser, not a picture of one, so everything works as usual: video, logins, downloads and extensions.

- **Docks into any area:** it follows the area when you resize it, hides when you switch workspaces, and minimises with Blender.
- **As many Browser areas as you like:** each one gets its own browser window.
- **Undock and dock again:** drag the browser out of its area by its tab and it becomes a normal floating window that stays above Blender. To put it back, drag it over any Browser area (the area lights up blue) and let go, or press the **circle** in the area's header. If the area already had a browser, that one floats out in its place.
- **Hide the browser** for a moment with the **eye** in the header, and show it again the same way. In an area with no browser docked, the eye minimises your floating browser windows to the taskbar, and brings them back.
- **Paste as Reference:** right-click an image in the browser, choose **Copy image**, then press the **image** button in the header. It lands in the 3D Viewport as a reference image at the 3D cursor, standing upright and facing the X axis (you see it straight on from the Right view, Numpad 3), and is packed into the .blend.
- **Picks up where you left off:** the browser reopens your last tabs the next time it starts.
- **Floating video:** for a small always-on-top video, use Chrome's own Picture-in-Picture (right-click the video twice, or the Picture-in-Picture button on the video).
- **A browser you already know:** tabs, address bar, Chrome's own bookmarks, Ctrl+T, Ctrl+L.
- **Kept separate from your everyday browser:** BlendBrowser uses its own browser profile, so your normal Chrome or Edge, and your accounts there, are never touched. Sign in inside BlendBrowser only if you want to.
- **Free and open source** (GPL-3.0-or-later).

## Requirements
- **Windows 10 or 11** (64-bit). macOS and Linux aren't supported yet.
- **Blender 4.2 or newer.**
- **Google Chrome or Microsoft Edge** installed. Edge comes with Windows.
- Blender's **Allow Online Access** turned on (Preferences > System > Network).

## Install
1. Download `blendbrowser_x.y.z.zip`.
2. In Blender: Edit > Preferences > Get Extensions, open the drop-down at the top right, choose **Install from Disk...** and pick the zip.
3. In any area, open the editor-type menu (top-left of the area) and choose **Browser**.

## Preferences
- **Browser:** Automatic (Chrome if installed, otherwise Edge), Chrome or Edge.
- **Home page:** what a new Browser window opens on.
- **Close When Unused (minutes):** frees the browser's memory when you're not using it. A browser window whose area you switched to another editor closes after this many minutes, with its tabs. With no Browser area left on screen, the whole browser closes, and your last tabs come back the next time you open a Browser area. The default is 10 minutes; 0 keeps it running, so switching back is always instant.

## Good to know
- **The minimise, maximise and close buttons** at the top right are Chrome's own, because it's a real browser window. Minimise and maximise snap straight back into the area; close reopens a fresh window after a moment.
- **Blender menus over a Browser area:** Blender draws its menus inside its own window, under the browser. The editor-type menu and the header's right-click menu move the browser aside while they're open; it comes back when you pick something, click elsewhere, press the button again or press Esc. For other menus that open over the area, press the eye to hide the browser for a moment.
- **A Browser area's header** shows only the editor-type menu and BlendBrowser's three buttons; the node editor's toolbar and sidebar stay hidden there.
- **Zoom (Ctrl + / Ctrl -)** is Chrome's, remembered per website: two windows on the same site zoom together.
- **Memory:** a browser you're not looking at keeps its tabs loaded (a few hundred MB, more with video). **Close When Unused** frees it (10 minutes by default).
- **"This browser profile is open in another window":** a window from BlendBrowser's profile is open outside Blender (for example, one you opened with Ctrl+N). Close it and the Browser comes back in the area.

## Privacy
BlendBrowser has no server and collects nothing. It starts Chrome or Edge on your computer with a separate profile stored in Blender's settings folder (`config/blendbrowser/profile`). Everything else is between you and the websites you visit, as in any browser.

## Development
- `blendbrowser/__init__.py` is the whole add-on: the Browser editor, the docking (Windows), the shared runtime and the add-on's register / preferences.
- Build the zip: `python tools/build_blendbrowser.py` → `addon/blendbrowser_<version>.zip` (the version comes from `VERSION` in the module).
- Test headless: `python tests/blendbrowser_test.py blendbrowser/__init__.py`, with `bpy` installed as a module, or in Blender: `blender -b --python tests/blendbrowser_test.py -- blendbrowser/__init__.py`.
- **Bundling:** another add-on can ship this same module and run it with `start()` / `stop()`. When several copies are installed, only the one with the highest `BUILD` runs the Browser and the others wait, so you never get two. Bump `BUILD` with every change and `VERSION` for each public release.

## License
Copyright (C) 2026 monkibizniz

BlendBrowser is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See [LICENSE](LICENSE) for the full text.
