# Physical Android and iOS acceptance

Status: not performed on physical devices. Screen-reader testing is outside the
owner's requested acceptance scope. Automated mobile emulation is separate evidence.

Use the approved current deployment over HTTPS: `https://cityreport.duckdns.org`.
The currently deployed older image cannot establish acceptance of the new build.
Direct camera access requires a secure browser context; loopback URLs on a phone
refer to the phone itself, not the development workstation.

Run once on Android Chrome and once on iOS Safari:

1. Sign in; open a new report. Allow camera access, capture a rear-camera photo,
   retake it, accept it, and verify preview/orientation.
2. Cancel capture; deny camera permission and verify the gallery fallback works.
3. Pick a gallery photo, enter a manual description/location, and submit. Confirm
   the saved report and photograph after refresh.
4. Open report history. Send a reply with photo evidence; verify upload progress,
   preview, download and the preserved draft after a rejected oversized file.
5. In an administrator account, reply with an attachment; verify the resident
   unread indicator and its clearing after viewing the response.
6. Check keyboard opening/closing, scrolling and portrait/landscape layout in
   Polish, English and Ukrainian. Verify Google sign-in using the registered
   production callback URI, then sign out.

Record device, OS/browser versions, release SHA, pass/fail and a brief reproduction
for failures. Keep passwords, email codes, OAuth URLs and private content out of
screenshots and shared logs.
