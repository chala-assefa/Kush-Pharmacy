# Kush Pharmacy POS v6.1 — Permanent Link & Chrome PWA Guide

## 1. One-Time Permanent Link Setup (Free)
1. Install **Tailscale** on your PC from https://tailscale.com and sign in.
2. (Optional) Install Tailscale on your phone and sign in with the exact same account to open the link from anywhere.

## 2. Launching the POS
1. Extract this ZIP folder. (Copy any existing `pharmacy.db` file into this folder to keep your saved medicines and sales.)
2. Right-click **`run_local.ps1`** and select **Run with PowerShell**.
3. Set your **Admin PIN** (default `1234`) and **Assistant/Cashier PIN** (default `0000`).
4. PowerShell will print your **Permanent Tailscale Link** (`http://<your-pc>:8000` and `http://100.x.x.x:8000`) and open it automatically in Chrome.
5. Bookmark that link in Chrome (`Ctrl + D`) — it will never change, even after restarting your PC or switching networks.

## 3. Installing as an App in Chrome (PC & Phone)
- **PC Chrome / Edge:** Click the **Install icon** on the right side of the Chrome address bar.
- **Android Chrome:** Tap **+ Install App** in the top bar (or **⋮ → Install app / Add to Home screen**).
