# Service tickets: manual accessibility checklist

This checklist is for a person who tests the service ticket portal and the ticket management screens by hand. You do not need to read code. It covers what the automated scan (axe, task 25.2) cannot judge: screen reader use, keyboard use, real colour contrast, 200 % text size in real browsers, and touch target size.

Requirements covered: R23.1 to R23.15, R8.9 (layout from 320 px), R12.5 and R17.5 (polling), and for the round-two screens R28.3, R28.4, R28.7 (branding header), R29.4 and R29.5 (Resolve form), R30.8 (settlement dialog), R31.6 (Excel export) and R32.9 (notification settings). The target is Israeli standard IS 5568 (WCAG 2.0) level AA. This pass is a self-check. It is not a formal conformance audit.

## 1. Before you start

### 1.1 Preconditions

- [ ] A **test environment** is running the build you want to accept. Do not test on production data.
- [ ] The feature flag is **on**: `SERVICE_TICKETS_ENABLED=true` in the environment of that build. Check: `/api/features` returns `service_tickets: true`, and `/service` shows the sign-in screen (with the flag off it shows the "service unavailable" page instead).
- [ ] `SERVICE_ACCESSIBILITY_CONTACT` is set (a flag-on deploy needs it for its pre-flight check). The portal does not display it (task 30.19), so its value does not affect any check below.
- [ ] At least one **category** is active (otherwise the ticket form cannot be completed).
- [ ] **Round-two data** is entered, so the screens of sections 4 (P4s, P4b) and 5 (M3r, M3p, M5e, M8 to M12) have something to show:
  - [ ] At least **three active settlements** (Settings, Settlements / הגדרות, ישובים), one with a long name and one whose name contains a quote or an ampersand. With no settlement the City field stays free text and P4s cannot be run.
  - [ ] At least **three active replaceable parts** (Settings, Replaceable parts / חלקים להחלפה) and one inactive part.
  - [ ] **Branding** (Settings, Branding / לוגו ושם החברה) with a company name and a logo. For P4b also prepare three states: name and logo, name only, logo only, and a state with neither. A test name such as `<b>Test</b> & Co` shows whether markup is shown as plain text.
  - [ ] At least one ticket **In progress** (needed for the Resolve form) and one ticket in status Received.
  - [ ] A Microsoft Excel (or LibreOffice Calc) installation on the test machine, for the export check in M5e.
- [ ] Test accounts exist:

| Account | Needed for | Notes |
|---|---|---|
| Resident A, state **initial password** (1234) | Forced change-password screen | Create in Management, Customers, "New customer". New customers must change the password at first sign-in. |
| Resident B, password already changed, with **no tickets** | Empty ticket list | |
| Resident C, password already changed, with **at least 3 tickets** in different statuses (received, in progress, resolved, cancelled), at least one marked **urgent**, and one with a **photo** and one without | List, detail, cancel dialog, list filters (P3f) | Use a JPEG under 10 MB for the photo. For P3f the tickets also need at least two categories, two different apartment numbers and two different opening dates. |
| Staff: role `admin` or `operations_admin` | All Management screens | |
| Staff: role `technician` | Not-authorized and "not available" checks, and the Resolve form (M3r) | A technician sees no configuration screens (also not Settlements, Replaceable parts or Branding). A technician can resolve a ticket and choose parts but cannot add parts. |
| Staff: a role outside admin, operations_admin and technician (for example accounting) | "Not authorized" screen | Optional but required for the not-authorized row. |

- [ ] You can run every item below in **both Hebrew (he) and English (en)**. Do each screen twice, once per language. The portal language switch is in the page header. Management screens follow the console language.
- [ ] Tools ready (see 1.2 and 1.3).

### 1.2 Equipment and assistive technology

Pick **one desktop** and **one mobile** screen reader and use the same pair for the whole pass. Write them in the recording block (section 11).

| Platform | Choose one | Browser to pair with |
|---|---|---|
| Desktop (Windows) | NVDA (free) or JAWS | NVDA: Firefox or Chrome. JAWS: Chrome or Edge. |
| Desktop (Mac) | VoiceOver (Cmd+F5) | Safari |
| Mobile (Android) | TalkBack | Chrome (or Samsung Internet) |
| Mobile (iPhone) | VoiceOver | Safari |

Hebrew speech: install or enable a Hebrew voice for the screen reader, otherwise Hebrew text is read letter by letter or skipped. If no Hebrew voice is available, say so in the notes and still check that the correct text is announced in writing (NVDA speech viewer, VoiceOver caption panel, or TalkBack "display speech output").

### 1.3 Browsers and sizes

Test the whole pass in at least one desktop browser and one phone browser from the support list of R24.1 (current and previous major versions of Safari on iOS, Chrome on Android, Samsung Internet; current Chrome, Edge, Firefox and Safari on desktop). Items marked **[all browsers]** below must be repeated in each browser you list in the recording block.

Viewport widths for the zoom check: **320, 768, 1280 and 1920 CSS pixels**. On desktop use the browser's responsive mode (F12, device toolbar) or resize the window. 320 px is the narrowest width; use a real phone or the responsive mode set to 320 wide.

### 1.4 How to record

Tick the box when the item passes. If an item fails, leave it empty, write the screen, language and step number in the issue tracker, and put the issue link in the recording block (section 11). Do not tick "N/A" without a reason in the notes.

---

## 2. The ten R23.11 portal screens and the other screens in scope

Portal screens are under `/service`. Management screens are under `/tickets`.

| # | Screen | Address | How to reach it |
|---|---|---|---|
| P1 | Sign-in | `/service` (signed out) | Open the address in a private window. |
| P2 | Forced change-password | `/service` (signed in as Resident A) | Sign in as Resident A. |
| P3 | Ticket list with tickets | `/service` | Sign in as Resident C. |
| P3e | Ticket list, empty | `/service` | Sign in as Resident B. |
| P3f | Ticket list search and status filters | `/service`, `/service?status=closed` | Sign in as Resident C. The form above the list. |
| P4 | New ticket form | `/service/new` | "New ticket" / "קריאה חדשה". |
| P4e | New ticket form with validation errors | `/service/new` | Press "Send ticket" / "שליחת הקריאה" with the required fields empty. |
| P4s | Settlement selection dialog | `/service/new` | Activate the City / ישוב control while at least one settlement is active. |
| P4b | Branding header above the page content | `/service` (sign-in and change-password included), `/service/new`, `/service/new/done`, `/service/tickets/<number>`, `/service/accessibility` | Open each screen, signed out and signed in, with branding set (and in the other branding states). It shows on the sign-in screen too. |
| P5 | Submission confirmation | `/service/new/done` | Send a valid ticket. |
| P6 | Ticket detail with photo | `/service/tickets/<number>` | Open a ticket with a photo. |
| P6n | Ticket detail without photo | same | Open a ticket with no photo. |
| P6c | Cancel dialog on the ticket detail | same | On an open ticket press "Cancel ticket" / "ביטול הקריאה". |
| P7 | Accessibility statement | `/service/accessibility` | Footer link. Also open it signed out. |
| P8 | Not found, unavailable | `/service/tickets/99999` (a number that is not yours), `/service/nothing-here`, and `/service` with the flag off | See P8a to P8d in section 4. |
| M1 | Dashboard | `/tickets` | Staff sign-in. |
| M2 | Ticket list | `/tickets/list` | "Tickets". |
| M3 | Ticket detail | `/tickets/list/<number>` | Open a ticket from the list. |
| M4 | Customers | `/tickets/customers` | "Customers". |
| M5 | Reports | `/tickets/reports` | "Reports". |
| M6 | Categories, field labels, form options | `/tickets/settings/categories`, `/labels`, `/options` | "System settings" in the navigation. |
| M7 | Not authorized | any `/tickets/...` address | Sign in as a role outside the three staff roles, or open a Management address while signed in as a resident. |
| M3r | Resolve form on the ticket detail | `/tickets/list/<number>` and `/tickets/list/<number>?resolve=1` | On an In progress ticket choose the Resolved action in the "Change status" section, or use "Resolve…" / "סימון כטופלה…" in the ticket list. |
| M3p | Parts selection dialog (inside the Resolve form) | same | In the Resolve form tick "Part replaced" / "חלק הוחלף" and press "Choose parts…" / "בחירת חלקים…". |
| M3c | Cancel dialog on the ticket detail (staff) | `/tickets/list/<number>` | On a Received or In progress ticket press "Cancel ticket…" / "ביטול קריאה…" in the "Change status" section. |
| M5e | Reports filters and Export to Excel | `/tickets/reports` | "Reports"; the filters "Part replaced" and "Settlement" and the button "Export to Excel" / "ייצוא ל-Excel". |
| M8 | Staff New ticket (customer picker) | `/tickets/list/new` | "New ticket" in the ticket list or on the dashboard. |
| M9 | Settlements | `/tickets/settings/localities` | "System settings", "Settlements" / "ישובים". |
| M10 | Replaceable parts | `/tickets/settings/parts` | "System settings", "Replaceable parts" / "חלקים להחלפה". |
| M11 | Branding (with file upload) | `/tickets/settings/branding` | "System settings", "Branding" / "לוגו ושם החברה". |
| M12 | Notifications (e-mail and Telegram for new tickets) | `/tickets/settings/notifications` | "System settings", "Notifications" / "התראות". |

---

## 3. Common procedures

Sections 4 to 6 refer to these by letter. Perform them on every screen in the order given in the per-screen tables.

### A. Desktop screen reader pass (NVDA, JAWS or VoiceOver)

- [ ] **A1 Title.** On arrival the window title names the screen followed by "Service tickets" (English) or "קריאות שירות" (Hebrew), for example "My tickets — Service tickets".
- [ ] **A2 Focus on heading.** After you move to the screen from another one, the screen reader reads the screen's main heading (`h1`) first.
- [ ] **A3 Landmarks.** The landmark list (NVDA: D key, or the elements list Insert+F7; VoiceOver: rotor) contains a banner (header), a main area and a footer (content info). On the portal there is also a navigation landmark ("Main navigation" / "ניווט ראשי") when signed in. On Management the navigation is "Service ticket navigation" / "ניווט קריאות שירות".
- [ ] **A4 One heading 1.** The headings list (NVDA: H key, or Insert+F7; VoiceOver rotor) shows exactly one level 1 heading, and the other headings follow in order without a jump.
- [ ] **A5 Skip link.** The first Tab press lands on "Skip to main content" / "דילוג לתוכן הראשי". Pressing Enter moves focus to the main area and the next Tab goes into the page content, not the header.
- [ ] **A6 Reading order.** Read the whole page with the arrow keys. The order matches the visual order, right to left in Hebrew and left to right in English.
- [ ] **A7 Names and roles.** Every button, link, input, select, checkbox and table is announced with a meaningful name and role. Nothing is announced only as "button" or "link" with no name, and no raw identifier or English key text appears in Hebrew.
- [ ] **A8 Language of speech.** The reader switches to the right voice for Hebrew and English text (for example the phone and ticket numbers are read as digits left to right).

### B. Mobile screen reader pass (TalkBack or VoiceOver on a phone)

- [ ] **B1** Swipe right through the whole screen. Every element is reached once, in visual order (in Hebrew the order runs right to left).
- [ ] **B2** Each element is announced with a name and role. Buttons, links and form fields can be activated with a double tap.
- [ ] **B3** The heading navigation (TalkBack: reading controls, Headings; VoiceOver: rotor, Headings) finds the main heading.
- [ ] **B4** Content of dialogs is read, and elements behind a dialog are not reachable while it is open.
- [ ] **B5** The on-screen keyboard shows a numeric keypad for the phone number and the password fields (phone number and 4-digit password).
- [ ] **B6** No control is hidden behind the on-screen keyboard or the browser bar when you focus it, and you can scroll to it.

### C. Keyboard-only operation

Unplug or ignore the mouse. Use Tab, Shift+Tab, Enter, Space, arrow keys and Escape.

- [ ] **C1 Reach everything.** Every link, button, input, select, checkbox, the photo control, the language switch and the refresh control can be reached and operated.
- [ ] **C2 Order.** The Tab order follows the visual reading order: right to left in Hebrew and left to right in English. It does not jump around the page.
- [ ] **C3 Visible focus.** The focused element always has a clearly visible outline (about 3 px). No element loses its outline. Take a screenshot of any element where you cannot see where focus is.
- [ ] **C4 No trap.** You can always Tab out of every region, forwards and backwards (except inside an open dialog, see C5).
- [ ] **C5 Dialogs.** Applies to the cancel dialog and the settlement selection dialog (portal), and to the customer dialogs, the configuration dialogs (including the Settlements and Replaceable parts dialogs) and the parts selection dialog of the Resolve form (management).
  - [ ] Opening the dialog moves focus into it.
  - [ ] Tab and Shift+Tab stay inside the dialog (focus wraps from last to first and back).
  - [ ] Escape closes the dialog (unless the dialog is busy sending a request).
  - [ ] After the dialog closes (by Escape or by a button), focus returns to the control that opened it, or to the screen's main heading after the action has changed the page.
- [ ] **C6 Activation.** Enter activates links and buttons, Space activates buttons and the checkbox, and arrow keys change the value of a select.
- [ ] **C7 Language switch (portal).** Focus the language switch, press Enter or Space. The language changes without reloading, and **focus stays on the language switch** (see item R23.9 in section 8).
- [ ] **C8 No keyboard-only dead end.** Complete the main task of the screen with the keyboard only (see the per-screen tables).

### D. Live-region announcements

These are read without you moving focus. Run them with a screen reader on. The portal has one polite region (`status`) and one assertive region (`alert`) at the page root.

- [ ] **D1 Language change.** Press the language switch. The screen reader says "Language changed to English." / "השפה שונתה לעברית." in the new language.
- [ ] **D2 Confirmation.** After a ticket is sent, the screen reader says "Ticket number <n> has been received." / "קריאה מספר <n> נקלטה במערכת." without you moving focus.
- [ ] **D3 Cancellation.** After a ticket is cancelled, "Ticket number <n> was cancelled." / "קריאה מספר <n> בוטלה." is read.
- [ ] **D4 Server or network error.** Make a request fail (for example switch the test machine offline and submit the form). A message that belongs to no single field ("We could not confirm that the ticket was sent…", the generic error, rate limit, "New tickets cannot be accepted at this time.") is read at once.
- [ ] **D5 Session expired.** Delete the token (sign out in another tab, or wait for the session to expire in the test environment) and trigger a request. The sign-in screen appears and "Your session has expired. Sign in again." / "פג תוקף ההתחברות. היכנסו שוב." is read.
- [ ] **D6 Status change by polling.** Open the ticket list as Resident C. In Management, change the status of one of that resident's tickets. Within about 30 seconds the portal reads "The status of ticket <n> changed: <status>" / "הסטטוס של קריאה <n> עודכן: <סטטוס>". Only the changed ticket is announced. A reload where nothing changed announces nothing.
- [ ] **D7 Polling keeps state (R23.15).** While you type in a form (or have the cancel dialog open), wait for a 30-second reload. Focus, scroll position and typed values stay as they were, and nothing is announced unless a status changed.
- [ ] **D8 Management notices.** Saving a configuration or customer change reads the success text ("The category was saved.", "The customer details were saved." and so on). A failed action reads its error at once.

### E. Text direction and language (RTL / LTR)

- [ ] **E1** In Hebrew the page flows right to left: text is right-aligned, the header and navigation start at the right edge, and the language switch label reads "English". In English the page flows left to right and the switch reads "עברית".
- [ ] **E2** The browser tab language (screen reader announces the right voice) and the page change together when you switch language. The language switch is read in the language it names (the word "English" with an English voice, the word "עברית" with a Hebrew voice).
- [ ] **E3** Phone numbers and ticket numbers always read and display left to right (digits in order, "0501234567", "10042") even inside Hebrew text. The phone input is left-aligned in both languages.
- [ ] **E4** Punctuation and brackets are on the correct side of Hebrew text, for example "(חובה)" after the label, and "Ticket 10042" in English text containing a Hebrew name does not reorder.
- [ ] **E5** Icons and arrows that show direction ("Back", "Previous", "Next", pagination) point the right way for the language.
- [ ] **E6** The focus order follows the reading order in the current language (see C2).

### F. Text zoom to 200 % in a real browser (R23.7)

Do this at each of 320, 768, 1280 and 1920 CSS pixels. [all browsers]

How to set 200 % text size:

- Desktop Chrome, Edge, Firefox: **Settings, Appearance, Font size** to "Very large" or Settings, Fonts, set the default font size to 32 px; or use browser zoom 200 % (Ctrl and plus until 200 %). For the 320 px width, zoom 400 % of a 1280 px window gives the same CSS width, which is also valid for this check.
- Firefox: Settings, General, Fonts, "Zoom text only" (View, Zoom, Zoom text only) and set 200 %.
- Safari on Mac: Safari, Settings, Advanced, "Never use font sizes smaller than 24", or Cmd and plus.
- Android Chrome: Settings, Accessibility, Text scaling to the maximum, or "Force enable zoom".
- iPhone Safari: Settings, Accessibility, Display and Text Size, Larger Text at the highest value, and the "aA" menu in Safari set to 200 %.

At each width:

- [ ] **F1** No horizontal scrolling of the page (apart from a table that sits in its own scrolling area, if the screen has one, and then the table can be reached and scrolled with the keyboard).
- [ ] **F2** No text is cut off, cropped, hidden behind another element, or replaced by "…".
- [ ] **F3** No text overlaps other text, an icon or a button.
- [ ] **F4** Every function still works: you can reach and press every button, open the language switch, use the photo control, tick the Urgent checkbox, operate the refresh control and read every error message.
- [ ] **F5** The header, language switch and footer stay usable and do not cover the content.
- [ ] **F6** Dialogs fit in the window, their buttons can all be reached (the dialog scrolls if needed), and the title is not cut off.

### G. Touch target size, 44 by 44 CSS pixels (R23.8)

Every control must be at least 44 by 44 CSS pixels, except links inside a sentence of running text. Check at 100 % text size at 320 px and at 1280 px.

How to measure: in the browser developer tools, select the element and read its size in the "Computed" or "Layout" panel (width and height of the box, including padding). Alternatively turn on "Show layout shift regions"/ruler overlay, or use the "Measure" tool in the Firefox responsive mode. On a phone, tap each control with a thumb: accidental taps on a neighbour mean the target is too small or too close.

- [ ] **G1** Buttons (including "Refresh", "Previous", "Next", "Send ticket", dialog buttons) are at least 44 by 44.
- [ ] **G2** Text inputs, selects and the textarea are at least 44 px high.
- [ ] **G3** The Urgent checkbox and any other checkbox have a hit area of at least 44 by 44 (the label next to it counts when tapping it toggles the box).
- [ ] **G4** The photo control ("Choose a photo" / "בחירת תמונה") and the remove button ("Remove the photo" / "הסרת התמונה") are at least 44 by 44.
- [ ] **G5** The language switch, the skip link when focused, the "Sign out" button and the footer "Accessibility statement" link are at least 44 by 44 (a footer link on its own line is not running text).
- [ ] **G6** Links in rows of the ticket list ("Open ticket <n>" / "פתיחת קריאה <n>") are at least 44 by 44 (or the whole row is the target).
- [ ] **G7** Management buttons and links (row actions, filters, pagination, navigation items) are at least 44 by 44 on a phone-sized view. The Management requirement for target size is not in R23.8, so a failure here is a note, not a defect. State the finding in the notes.

### H. Colour contrast in real rendering (R23.4)

axe computes contrast from styles and cannot judge text over images, hover and focus states, disabled looks, or custom browser themes. Check by eye and with a tool in both languages.

Tool: browser DevTools colour picker (shows the ratio), or the free "Colour Contrast Analyser" (TPGi), or WebAIM Contrast Checker with the colour values you read.

Required ratios:

| What | Minimum |
|---|---|
| Normal text (below 18 pt, or below 14 pt bold) | 4.5:1 |
| Large text (18 pt or more, or 14 pt bold or more) | 3:1 |
| Border of an input, select, checkbox, button (the part that shows where the control is) | 3:1 against the background |
| Focus indicator (the outline) | 3:1 against the colours next to it |

- [ ] **H1** Body text, headings, labels and hints (for example "10 digits, for example 0501234567") meet 4.5:1.
- [ ] **H2** Placeholder text and hint text, link text in the footer, pagination text meet 4.5:1.
- [ ] **H3** Error messages (red notices and field errors) meet 4.5:1 on their background.
- [ ] **H4** Status labels (Received, In Progress, Resolved, Cancelled), the "Urgent" marker and the management "SOS" marker meet 4.5:1 on their badge background.
- [ ] **H5** Buttons: label text on the button colour meets 4.5:1, in the normal, hover, pressed and **disabled-while-sending** state ("Sending…", "Signing in…"). Disabled controls are allowed to be below ratio only if the page still states the state in text.
- [ ] **H6** Borders of inputs, selects, checkboxes, the photo control and button outlines meet 3:1.
- [ ] **H7** The focus outline meets 3:1 against both the element and the page background, on a light surface and on any coloured badge or banner.
- [ ] **H8** Text on the photo area or over any image meets the ratio (the photo itself is not text and is not tested).
- [ ] **H9** The page still looks right in the operating system's high-contrast mode (Windows "Contrast themes") with no text disappearing and focus still visible.

### I. No information by colour alone (R23.5, R23.12)

- [ ] **I1** Ticket status is always written as text (Received / In Progress / Resolved / Cancelled, נקלטה במערכת / בטיפול / טופלה / בוטלה), with or without an icon. Switch the screen to greyscale (Windows: Settings, Accessibility, Colour filters, Greyscale; iPhone: Display & Text Size, Colour Filters; Android: Colour correction, Grayscale) and confirm every status can still be told apart.
- [ ] **I2** An urgent ticket is marked with the text "Urgent" / "דחוף" on the portal and "SOS" in Management, not only a colour or a red row.
- [ ] **I3** Required fields are marked with the visible text "(required)" / "(חובה)", not only an asterisk or colour.
- [ ] **I4** A field with an error shows an error message in text next to it (starting with "Error:" / "שגיאה:" for screen readers), not only a red border.
- [ ] **I5** The selected / current navigation item is distinguishable without colour (underline, weight, or the screen reader says "current page").
- [ ] **I6** Links inside running text are distinguishable from the text around them without colour (underline), or have 3:1 contrast with the text around them and an additional cue on hover and focus.

---

## 4. Portal screens

For each row, run the common procedures named in the "Common" column plus the screen-specific steps. Repeat in he and en. Mark the result for each screen reader in the recording table in section 11 (one line per screen and language).

### P1. Sign-in (`/service`, signed out)

Common: A, B, C, D5, E, F, G, H, I.

- [ ] Page title is "Sign in — Service tickets" / "כניסה — קריאות שירות". The `h1` reads "Sign in to service tickets" / "כניסה לקריאות שירות".
- [ ] Fields "Phone number" and "Password" (מספר טלפון, סיסמה) each have a visible label that the screen reader reads on focus, and the hints ("10 digits, for example 0501234567", "4 digits") are read after the label.
- [ ] Keyboard: Tab goes phone, password, "Sign in" button. Enter in either field submits. The password field shows dots, not characters.
- [ ] Wrong credentials: the message "The phone number or password is incorrect." / "מספר הטלפון או הסיסמה שגויים." is read and shown, and focus goes to a sensible place (the first field or the message), not to the page top.
- [ ] While sending, the button reads "Signing in…" / "מתחבר…" and cannot be activated twice.
- [ ] Rate limit (try 6 wrong passwords): the "Too many failed attempts…" message with the wait time ("Try again in N seconds.") is read at once.
- [ ] The footer link "Accessibility statement" / "הצהרת נגישות" is present on this screen.
- [ ] Language switch keeps what you typed in both fields and keeps focus on the switch (C7).
- [ ] Phone keypad on the phone (B5).

### P2. Forced change-password (sign in as Resident A)

Common: A, B, C, E, F, G, H, I.

- [ ] Title "Choose a new password — Service tickets" / "בחירת סיסמה חדשה — קריאות שירות".
- [ ] Fields "Current password" and "New password", each with a label, and the hint "Exactly 4 digits" is read.
- [ ] Entering a wrong current password reads "The current password is incorrect." and keeps the other typed values.
- [ ] A new password equal to the initial password (1234) is rejected with a field error that the screen reader reads when the field receives focus.
- [ ] On every path (typing the address `/service`, `/service/new`, or a ticket address), you land on this screen first and cannot reach the list until the password is changed.
- [ ] After a successful change you reach the ticket list.

### P3. Ticket list with tickets (Resident C)

Common: A, B, C, D6, D7, E, F, G, H, I.

- [ ] `h1` "My tickets" / "הקריאות שלי". The table is announced as "List of my tickets" / "רשימת הקריאות שלי" with column headers Ticket number, Category, Date opened, Status (מספר קריאה, קטגוריה, תאריך פתיחה, סטטוס). Moving through cells reads the header for each cell.
- [ ] Each row link is announced as "Open ticket <n>" / "פתיחת קריאה <n>". The ticket number is read as digits.
- [ ] Status is text on every row. The urgent ticket shows "Urgent" / "דחוף" as text.
- [ ] The buttons "New ticket" and "Refresh" can be reached and operated with the keyboard and with the screen reader. After "Refresh" the focus stays on the button.
- [ ] Wait 30 seconds without touching anything. Focus and scroll position do not move (D7). Change a status in Management and confirm the announcement (D6).
- [ ] Pagination (if more than one page; add enough tickets or lower the page size in the test environment): the navigation is "List pages" / "עמודי הרשימה", the buttons read "Previous" and "Next", and "Page 1 of 2" is read. After changing page, focus goes to the `h1`.
- [ ] A page number that does not exist in the address shows "That page is not available. Showing page N." and the message is read.

### P3f. Ticket list search and status filters (Resident C)

Common: A, B, C, D4, D7, E, F, G, H, I. Requirements R12.12 and R23. Check it in Hebrew (RTL) and in English, and at 320 px and at 200 % text zoom.

- [ ] The form above the list is a search landmark named "Search my tickets" / "חיפוש בקריאות שלי" (it appears in the landmark list, A3). There is still exactly one `h1`, "My tickets" / "הקריאות שלי".
- [ ] Collapsible search (task 30.38): on load without filters in the address, only "New ticket", "Refresh", "Search requests" / "חיפוש קריאות" and the list are visible (no search form). The button is reached by keyboard, is at least 44 by 44, is read as a button "collapsed" (`aria-expanded="false"`), and Enter or Space opens the form and it is read "expanded". Focus moves to the "From date" field when the user opens it (not on page load). Search and Clear keep the form open. Closing it does not clear the filters: while it is closed and filters are active the button text reads "Search requests (filters on)" / "חיפוש קריאות (מסננים פעילים)" (text, not colour only). Opening the page with `?status=closed` shows the form already open.
- [ ] Every control has a visible label that is read on focus: "From date" / "מתאריך", "To date" / "עד תאריך", "Apartment number" / "מספר דירה", "Category" / "קטגוריה", "Status" / "סטטוס". The two date fields are native date controls and can be set with the keyboard. The apartment field stops at 20 characters.
- [ ] The category select lists "All categories" / "כל הקטגוריות" first and then only the active categories, in the current language. The status select lists "All statuses" / "כל הסטטוסים", then Received, In Progress, Resolved, Cancelled (נקלטה במערכת, בטיפול, טופלה, בוטלה). The "closed" status reads "Resolved" / "טופלה".
- [ ] The buttons "Search" / "חיפוש" and "Clear" / "ניקוי" have visible text, are at least 44 by 44 (G), and are reached in the order From date, To date, Apartment number, Category, Status, Search, Clear. Enter in the apartment field runs the search.
- [ ] After "Search" the list shows only the matching tickets and the live region reads "Found N tickets." / "נמצאו N קריאות." without moving focus, like the other messages of section D. The count is read once, not again at the next 30-second reload (D7). Searching again with unchanged values also reads the count.
- [ ] A search with no match shows "No tickets match your search." / "לא נמצאו קריאות התואמות לחיפוש." (read in the live region as well), not "You have no service tickets yet.", and the form stays so the search can be changed.
- [ ] "Clear" empties every field, shows the full list, and reads the count.
- [ ] The filters are in the address (for example `?status=closed&apartment=12`). Reload keeps the values in the form and the filtered list. The browser Back button returns to the earlier search and the form shows its values. A new search goes back to page 1 (when there is more than one page) and the page links keep the filters.
- [ ] A start date after the end date: the error "Error: The date range is not valid. …" / "שגיאה: טווח התאריכים אינו תקין. …" shows below the two date fields, the fields are marked invalid, and the screen reader reads the error when the field is focused (`aria-describedby`) and in the live region. It does not show the "Could not load your tickets." message, and the list is not retried every 30 seconds. Change a date and search again: the error goes.
- [ ] A hand-edited address with an unknown category (`?category_id=zzz`) shows the error "One of the selected filters is not valid." below the apartment, category and status fields, and the category select shows "Selected category" / "הקטגוריה שנבחרה", not "All categories".
- [ ] In Hebrew the form fields, labels and buttons are mirrored (first field on the right), and the date and apartment values are not scrambled. At 320 px and at 200 % zoom the fields stack and nothing is cut off or overlaps.
### P3e. Ticket list, empty (Resident B)

Common: A, B, C, E, F, G, H.

- [ ] The message "You have no service tickets yet." / "עדיין אין לכם קריאות שירות." is read, and the action "Open a new ticket" / "פתיחת קריאה חדשה" is reachable by keyboard.
- [ ] No empty table is announced.

### P4. New ticket form (`/service/new`)

Common: A, B, C, D4, E, F, G, H, I.

- [ ] `h1` "New service ticket" / "קריאת שירות חדשה". The note "Fields marked (required) must be filled in." is read.
- [ ] Every field has a visible label read on focus: Settlement, Apartment number, Issue category, Issue description, Photo, Urgent (ישוב, מספר דירה, קטגוריית תקלה, תיאור התקלה, תמונה, דחוף). The labels may have been changed by the business in Management, M6; then they must match the configured text.
- [ ] Numeric apartment (task 30.38): the Apartment number field opens the numeric keypad on the phone, takes digits only (typing letters, spaces or signs adds nothing; pasting "12א" gives "12"), stops at 6 digits, and has no autofill suggestions. The label and "(required)" are unchanged. A legacy apartment such as "4B" in the resident record starts the field empty. Sending an empty or invalid value shows "Enter the apartment number: digits only, up to 6." / "הזינו את מספר הדירה: ספרות בלבד, עד 6." beside the field, and the error summary link moves focus to it.
- [ ] Required fields say "(required)" / "(חובה)" in the label text, and the screen reader says "required" on focus. The Description field says "(required)" only when the Description is set to be required in the form options (M6), and "(optional)" / "(אופציונלי)" otherwise. Test both settings.
- [ ] The category select opens with the keyboard and lists the active categories in the current language. The first option "Choose a category" / "בחרו קטגוריה" is not a valid choice.
- [ ] Photo control: with the keyboard, Tab to "Choose a photo", press Enter or Space, the file picker opens. On the phone, the picker offers camera and gallery. After choosing, "Photo selected: <file name>" is read, a preview appears with the alternative text "The photo to attach to the ticket" / "התמונה שתצורף לקריאה", and "Remove the photo" removes it and returns focus to a sensible control.
- [ ] The Urgent checkbox can be ticked with Space. Its help text "Select if the problem is urgent." is read.
- [ ] Tab order is Settlement, Apartment, Phone, Category, Description, Photo, Urgent, "Send ticket", "Submit and report another fault for this apartment" / "שליחת הקריאה ופתיחת תקלה נוספת על דירה זאת", "Cancel and return to the list" (reading order). Enter in a text field sends with "Send ticket" and goes to the confirmation. Both submit buttons have visible text, wrap onto separate lines at 320 px and at 200 % text zoom in Hebrew (RTL) and English, and show "Sending…" on the pressed button only while both are disabled.
- [ ] "Submit and report another fault" (task 30.20): after it succeeds the form stays open, Settlement/City, Apartment and Phone keep what was typed, Category, Description, Urgent and the photo are cleared, focus is on the Category select, and above the form a message "Ticket <number> was sent. You can report another fault for the same apartment." / "קריאה מספר <number> נשלחה. אפשר לפתוח קריאה נוספת לאותה דירה." is read once by the screen reader (as a status, without interrupting). The number is in left-to-right order inside the Hebrew sentence. The ticket list shows the new ticket.
- [ ] Sending: the button reads "Sending…" / "שולח…" and a second activation is not possible while sending.
- [ ] Language switch keeps every typed value, the chosen category, the Urgent tick and the chosen photo, and keeps focus on the switch.
- [ ] Phone keypad and the on-screen keyboard do not hide the focused field (B6).

### P4e. New ticket form with validation errors

Common: A, B, C, D, E, F, H, I.

- [ ] Press "Send ticket" with the required fields empty. **Focus moves to the first failing field** in reading order (R23.13), and the screen reader reads its label, "invalid" and the error message.
- [ ] Every failing field has its own text error under or next to it, and the screen reader reads that message when each of those fields receives focus (the message is linked to the field).
- [ ] The summary "Correct the fields marked in the form." / "יש לתקן את השדות המסומנים בטופס." is read.
- [ ] Errors are not shown by colour alone (I4) and meet contrast (H3).
- [ ] Correcting a field and sending again removes its error. Typed values stay.
- [ ] A photo that is too large or a file that is not an image shows the matching message ("The photo is too large. Choose a photo of up to 10 MB.") and the message is read.

### P4s. Settlement selection dialog (`/service/new`, at least one active settlement)

Common: A, B, C5, D, E, F6, G, H, I. Requirement R30.8.

- [ ] The City field (label "Settlement" / "ישוב", or the text the business set in M6) is a **button** that shows "Choose a settlement" / "בחרו ישוב" until a settlement is chosen. The screen reader reads the label, the current value and that it opens a dialog. With no active settlement, the field is a plain text box instead (check this once with the list empty, by deactivating all settlements on the test system).
- [ ] Activating the button opens a dialog titled "Choose a settlement" / "בחירת ישוב". The screen reader announces a dialog with that title.
- [ ] **Focus goes into the search box** when the dialog opens. The box has a visible label "Search for a settlement" / "חיפוש ישוב" that is read on focus.
- [ ] **Live match count.** Type part of a name. Without moving focus the screen reader reads the count ("2 settlements found." / "נמצאו שני ישובים.", "1 settlement found." / "נמצא ישוב אחד.", or "No settlements match." / "לא נמצאו ישובים תואמים."). Also check the count for 3 or more ("3 settlements found." / "נמצאו 3 ישובים.").
- [ ] **Listbox.** The matches are announced as a list box with options. Press the Down arrow in the search box to move to the first option, then Up and Down to move between options. Up from the first option returns to the search box. The currently chosen settlement (if any) is announced as selected.
- [ ] Settlement names show in the current language (Hebrew names in Hebrew, English names in English), and a name of the other language is not mixed in. Hebrew and English names are each read with the right voice and are not reordered (dir auto).
- [ ] Enter or Space on an option chooses it, closes the dialog and puts it into the form.
- [ ] **Focus trap.** Tab and Shift+Tab stay inside the dialog (search box, options, "Cancel" / "ביטול") and wrap around. Content behind the dialog cannot be reached with the screen reader (B4).
- [ ] **Escape** closes the dialog without changing the field. The "Cancel" button does the same.
- [ ] **Focus return.** After a choice, Escape or Cancel, focus is back on the City button that opened the dialog.
- [ ] **Chosen value shown as text.** After a choice the button shows the settlement name as visible text (not only in a hidden value), and the screen reader reads it as the value of the field. Switch the language: the same settlement shows with its name in the other language, and the typed values of the other fields stay.
- [ ] Sending the form with no settlement chosen shows the field error (P4e) linked to the City button, and focus goes to it as the first failing field.
- [ ] Touch targets (G): the City button, the search box, every option row and "Cancel" are at least 44 px high. With 200 % text (F6) the dialog fits the window, the list scrolls inside the dialog, and the title and Cancel stay reachable.
- [ ] A name with a quote or an ampersand is shown literally and is read correctly.

### P4b. Branding header (every portal screen)

Common: A, B, E, F, H. Requirements R28.3, R28.4, R28.7. Check it on the sign-in screen, the forced change-password screen, the ticket list (`/service`), the new-ticket page (`/service/new`), the confirmation (`/service/new/done`), a ticket detail, the accessibility statement (`/service/accessibility`) and the not-found screen, not only on the form.

- [ ] **Name and logo set.** Above the page content, and above the page title (for example "My tickets" or "New service ticket"), the logo and the company name show, **once** on each screen (on the new-ticket page too, not twice). Moving between the list, the form and a detail does not make the logo flash or reload. The logo is an image whose **text alternative equals the company name** (check in the developer tools, Accessibility panel, or with the screen reader: the image is read as the company name). The name below or beside it is visible text.
- [ ] **Name only.** The name shows as text and nothing else (no empty image, no broken image icon).
- [ ] **Logo only.** The logo shows and its text alternative is **empty** (the screen reader skips it and does not read a file name or "image").
- [ ] **Neither set.** Nothing is rendered for the branding: no heading, no placeholder, no broken image and no empty gap above the title. The first thing in the main area is the page title. Compare the screen with a state where the branding was removed and confirm the title position is the same as before the feature.
- [ ] **Plain text.** With the test name `<b>Test</b> & Co` the characters are shown literally (the tags are visible, nothing is bold) and the screen reader reads them as text.
- [ ] The company name is **not a heading** (the headings list still has one level 1 heading, the page title), and the order in the reading flow is branding first, then the page title.
- [ ] A long company name wraps and does not overflow at 320 px and at 200 % text (F). A name in Hebrew shows right to left and a name in English left to right (dir auto), whatever the page language.
- [ ] **Sign-in and change-password screens.** The sign-in screen and the forced change-password screen show the logo and the company name above their page title, once, like every other screen. They load without a token: in the developer tools, Network panel, signed out, the requests `/api/service/public/branding` and `/api/service/public/branding/logo` carry no Authorization header. The accessibility statement shows them too.
- [ ] If the logo cannot be loaded (block `/api/service/public/branding/logo` in the developer tools), every screen still works and shows the name only, without an error. If the name request cannot be loaded (block `/api/service/public/branding`, or an answer 429 or 503), the screens show no branding, no error of their own, and a signed-in customer is not signed out.
- [ ] The logo and the name meet contrast (H) and the logo does not carry information that appears nowhere else (the name is the text alternative).

### P5. Submission confirmation (`/service/new/done`)

Common: A, B, C, D2, E, F, G, H.

- [ ] After a successful send, the title is "Ticket sent — Service tickets" / "הקריאה נשלחה — קריאות שירות". The message "Ticket number <n> has been received." / "קריאה מספר <n> נקלטה במערכת." is read **without moving focus** (D2) and is also visible on the screen.
- [ ] The button "Go to my tickets" / "לרשימת הקריאות" is reachable and works.
- [ ] Reloading the browser on the confirmation screen shows the same confirmation again and sends no second ticket. Opening `/service/new/done` directly (typed address or bookmark) shows the neutral "My tickets" page with the text "There is no new ticket to confirm here…", never a ticket number you did not just send.

### P6. Ticket detail, with a photo and without (open from the list)

Common: A, B, C, D3, D6, D7, E, F, G, H, I.

- [ ] `h1` "Ticket <n>" / "קריאה <n>". The back link "Back to the list" / "חזרה לרשימה" and "Refresh" are reachable.
- [ ] The field names and values (Ticket number, Status, Date opened, Settlement, Apartment, Category, Description) are read as pairs. The date is shown as DD/MM/YYYY. If there is no description, "No description was entered." is shown and read.
- [ ] **With photo:** the photo has the text alternative "Photo for ticket <n>, <category name>" / "תמונה לקריאה <n>, <קטגוריה>" (read by the screen reader). While loading, "Loading the photo…" is shown. A failed load shows "Could not load the photo." with a retry button.
- [ ] **Without photo:** no empty image, no broken image icon, and no stray "image" announcement.
- [ ] The status is text, and the urgent marker is text.
- [ ] "Cancel ticket" / "ביטול הקריאה" appears only for a ticket that can still be cancelled. It does not appear for resolved or cancelled tickets.
- [ ] **Cancellation reason block (R13.12).** Open a ticket that staff cancelled with a reason (see M3c). Below the fields there is a block with the heading "Cancellation reason" / "סיבת הביטול" (an `h2`), and the screen reader reads the heading and then the reason text in that order. The reason is plain text: line breaks are kept, a reason typed in Hebrew is read right to left inside the English screen and the other way round (`dir=auto`), and nothing the staff member typed is treated as markup. A ticket the resident cancelled, and every ticket that is not cancelled, shows **no** block and no empty heading.

### P6c. Cancel dialog (ticket detail)

Common: A, B, C5, D3, E, F6, G, H.

- [ ] Activating "Cancel ticket" opens a dialog. The screen reader announces a dialog with the title "Cancel ticket" / "ביטול קריאה" and reads the message "Cancel ticket number <n>? A cancelled ticket cannot be reopened…".
- [ ] Focus moves into the dialog. Tab and Shift+Tab stay inside it. Content behind the dialog cannot be reached with the screen reader (B4).
- [ ] Escape closes the dialog and keeps the ticket. Focus returns to the "Cancel ticket" button or to the page heading.
- [ ] "No, keep the ticket" / "לא, להשאיר את הקריאה" closes the dialog and changes nothing.
- [ ] "Yes, cancel the ticket" / "כן, לבטל את הקריאה" shows "Cancelling…" / "מבטל…" and while pending Escape and double activation do nothing harmful. After success the status shows Cancelled / בוטלה and "Ticket number <n> was cancelled." is read (D3). Focus is on the page heading, not lost on the page.
- [ ] A failed cancel keeps the dialog or page usable and reads "Could not cancel the ticket." at once.
- [ ] **Reload survival:** with the dialog open, wait for the 30 s reload (D7). The dialog stays open and focus stays inside it.
- [ ] Target size and contrast of the dialog buttons (G1, H5).

### P7. Accessibility statement (`/service/accessibility`)

Common: A, B, C, E, F, G, H.

- [ ] Opens **without signing in** (try in a private window) in both languages.
- [ ] `h1` "Accessibility statement" / "הצהרת נגישות". Section headings follow in order: standard and conformance level, what the portal provides, known limitations. There is no "accessibility requests" section.
- [ ] The text names **IS 5568 at level AA** (תקן ישראלי 5568, רמת AA).
- [ ] The known limitations are listed.
- [ ] **No accessibility contact** (phone number or email address) is shown on the statement, and the footer of every portal screen shows only the statement link, with no "Accessibility requests" / "פניות בנושא נגישות" line. This is a user decision (task 30.19); see note N4 in section 10.
- [ ] The **date of the last update** is shown (format DD/MM/YYYY) and is correct for this release. See note N3 in section 10.
- [ ] The link to the statement is in the footer of every portal screen: sign-in, change-password, list, form, confirmation, detail, not found. Check each one.

### P8. Not found and unavailable

Common: A, B, C, E, F, G, H.

- [ ] **P8a Ticket not found.** Open `/service/tickets/99999` (a number that does not exist or belongs to another resident). `h1` "Ticket not found" / "הקריאה לא נמצאה", with the text and a "Back to my tickets" button. The message must not reveal whether the ticket exists for someone else.
- [ ] **P8b Page not found.** Open `/service/nothing-here`. `h1` "Page not found" / "הדף לא נמצא", with the back button.
- [ ] **P8c Service unavailable (flag off).** In a second test environment, or after turning the flag off, open `/service` and `/service/new`. The page shows the same bilingual text "השירות אינו זמין כרגע / The service is currently unavailable" on every address, is readable by the screen reader, and has no link to any ticket screen.
- [ ] **P8d Could not check availability.** Block `/api/features` (offline or developer tools, Network, block request URL). The message "Could not check whether the service is available. Try again." is read and the retry button works.

---

## 5. Management screens

Management screens are used by staff on a desktop and do not have a mobile screen reader requirement. Still run the desktop screen reader pass (A) and keyboard pass (C) on each, and the sections F, H, I. Use steps B and G on a phone-size view only for notes. Do each screen in both languages.

### M1. Dashboard (`/tickets`)

- [ ] `h1` "Dashboard" / "לוח בקרה". The three figures (Open tickets, In progress tickets, Urgent (SOS) tickets) are read as label then value, and each has a "Show tickets" link whose name includes both the label and the value.
- [ ] Only for admin and operations_admin, and only when the server reports that ticket numbers are running low: the warning "Only N ticket numbers are left…" is shown and is read by the screen reader as a status message. A technician never sees it. If you cannot make the system report it in the test environment, mark this line N/A with that reason.
- [ ] While figures load, "Loading…" is announced. A failed load reads "Could not load the figures." at once.
- [ ] **Polling.** Leave the page for 30 seconds: the figures refresh with no change to focus or scroll (D7). With the tab in the background nothing is requested (check in developer tools, Network). On returning to the tab the figures refresh at once. If the refresh fails, the old figures stay and "These figures are not current" is shown.
- [ ] Each "Show tickets" link goes to the ticket list with the matching filter.
- [ ] **Back to Hours** (task 30.26, R19.18). Signed in as admin and as operations_admin, the first entry of the sidebar, above "Dashboard" and set apart by a line, is the link "Back to Hours" / "חזרה למערכת השעות", in a list named "Hours system" / "מערכת השעות" inside the "Service ticket navigation" landmark. It is reachable with Tab, its name is read, Enter opens the Hours console dashboard (`/`), and on a phone-sized view it closes the menu drawer like the other entries. Signed in as a technician, the link is absent.

### M2. Ticket list (`/tickets/list`)

- [ ] `h1` "Service tickets" / "קריאות שירות". The filter area is a search landmark named "Filters" / "סינון". Every filter control has a label: search by ticket number, Status, Category, Settlement, Urgent only, From date, To date, "Urgent open tickets first".
- [ ] The result table has headers (Ticket number, Opened, Customer, Settlement, Apartment, Category, Status, Assigned technician, Urgency). The ticket number links read "Open ticket <n>".
- [ ] The total count "Total: N" is read as a status message after search and after filtering.
- [ ] Status is text, and urgent tickets say "SOS" as text, not only a red row (I2).
- [ ] The row action buttons read the action and the ticket, for example "Move to in progress, ticket 10042". Activating one changes the status, and the new status is shown as text. A failed action reads "The action … on ticket … failed." at once.
- [ ] An empty result reads "No tickets match the search and filters." A list error shows "Could not load the ticket list." with a working "Try again" button.
- [ ] Pagination navigation "List pages" and the range text "1–20 of N" are read.
- [ ] Keyboard: you can search, filter, open a ticket, run a row action and change page without a mouse.

### M3. Ticket detail (`/tickets/list/<number>`)

- [ ] `h1` "Ticket <n>" / "קריאה <n>". Section headings (Ticket details, Photo, Change status, Assigned technician, Treatment history) are `h2` and in order.
- [ ] Customer, phone, settlement, apartment, category, description, opened date are read as label and value. The phone and ticket number read left to right.
- [ ] Photo (when present): alternative text "Photo for ticket <n>, <category>", and the "Open the photo at full size" link works with the keyboard.
- [ ] The replaced parts, when the ticket has any, show under the heading "Parts replaced" / "חלקים שהוחלפו" as text, in the current language. Resolving a ticket is done only through the Resolve form (M3r), never by a single button press.
- [ ] Change status: the allowed status choices are buttons or a select with labels. On moving to "in progress" the optional "Assigned technician name (optional)" field has a label and the hint "If no name is entered, your username is used." A failed change reads the error at once, and a status that changed meanwhile shows the current status.
- [ ] Assigned technician: the field has a label and the hint "Up to 100 characters". Saving reads "The technician name was saved.".
- [ ] Treatment history: the note "The history is an internal working log and is not shown to the customer." is present. Adding and editing an entry works by keyboard. Each entry shows its time and the technician, and the entry form fields have labels.
- [ ] A ticket number that does not exist shows "Ticket not found" with a link back.

### M3r. Resolve form (ticket detail) and M3p. Parts selection dialog

Common: A, C, C5 (for M3p), D8, E, F, H, I. Requirements R29.4, R29.5, R23.12. Run it as an admin or operations_admin user and once as a technician.

- [ ] On an In progress ticket the Resolved action in the "Change status" section opens the form on the detail page under that section, and the status is **not** changed until the form is sent. The form is a region named "Mark the ticket as resolved" / "סימון הקריאה כטופלה" with a heading, and **focus goes to the service history field** when it opens.
- [ ] **Fields and labels.** "Service history" / "היסטוריית טיפול" (required, with the hint "What was done on this ticket, 1 to 2000 characters."), "Technician name" / "שם הטכנאי" (required, prefilled with the assigned technician or the signed-in user name), and the checkbox "Part replaced" / "חלק הוחלף". Each has a visible label read on focus, the required marking is text (I3), and the hints are read after the label.
- [ ] **Required history text.** Press "Mark as resolved" / "סימון כטופלה" with the history field empty (or only spaces). The ticket stays In progress, the field error "The treatment description is not valid. Enter 1 to 2000 characters." / the Hebrew equivalent shows next to the field and is read when the field has focus.
- [ ] **Technician name.** An empty technician name is refused in the same way, with its own field error. A name of more than 100 characters is refused.
- [ ] **Part replaced checkbox.** Space ticks and unticks it. With the box ticked, the buttons "Choose parts…" / "בחירת חלקים…" appear and the text "No parts chosen yet." / "טרם נבחרו חלקים." is shown. With the box unticked, no part list is shown or sent.
- [ ] Ticking "Part replaced" and pressing Resolve without choosing a part is refused with the field error (`part_required`) next to the choose-parts button.
- [ ] **Focus management after errors.** After a refusal (empty history, empty name, no part, or a server refusal), **focus moves to the first failing field in reading order** (history, then technician name, then the choose-parts button), and the screen reader reads its label and error. When the server refuses without naming a field (for example "The ticket status changed meanwhile"), the message "The ticket could not be marked as resolved." is read at once (alert) and focus moves to that message.
- [ ] **Values kept.** After every refusal the typed history, the technician name, the checkbox and the chosen parts are all still there.
- [ ] **Success.** After a successful resolve the status shows as "Resolved" / "טופלה" as text, the form closes, **focus moves to the "Change status" heading** and the message "Ticket <n> was marked as resolved." / "קריאה <n> סומנה כטופלה." is shown and read. The chosen parts show under "Parts replaced" and the history entry shows in the treatment history. Focus is never lost on the page.
- [ ] **`?resolve=1` from the list.** In the ticket list, the "Resolve…" link of an In progress ticket (its accessible name includes the ticket number) opens the detail page with the form **already open**, and the status was **not** changed by the list. Reloading the page, or opening the ticket again later, does not reopen the form (the parameter is removed from the address). For a ticket that is not In progress the list offers no Resolve link, and typing `?resolve=1` by hand on such a ticket opens no form.
- [ ] Cancel closes the form without changing the ticket and moves focus to the "Change status" heading.

**M3p. Parts selection dialog.**

- [ ] "Choose parts…" opens a dialog titled "Choose the replaced parts" / "בחירת חלקים". Focus moves into it, Tab and Shift+Tab stay inside, Escape closes it without changing the chosen parts, and focus returns to the "Choose parts…" button (C5).
- [ ] The parts are a group of **checkboxes** (group name "Parts replaced" / "חלקים שהוחלפו"), each with the part name in the current language, only active parts. Space toggles each one. Several parts can be ticked (**multi-select**).
- [ ] **Live count.** After each tick or untick the screen reader reads "Selected: 2 (up to 20)" / "נבחרו: 2 (עד 20)" without focus moving.
- [ ] "Done" / "סיום" closes the dialog and the chosen parts are shown as **text** in the form ("Chosen parts: …" / "חלקים שנבחרו: …"), the button changes to "Change" / "שינוי". Escape or "Cancel" keeps the earlier choice.
- [ ] While the parts load, "Loading the parts…" is read. A load failure reads "Could not load the list of parts." at once and the dialog can still be closed. With no active part, the dialog says that there are no active parts and that parts are added on the Replaceable parts screen.
- [ ] A **technician** can open the dialog and choose parts (the list comes from the read-only active-parts list), and sees no "Add part" control anywhere.
- [ ] Pressing Enter in the dialog does not submit the Resolve form behind it.
- [ ] Targets (informative, G7) and 200 % text (F6): the dialog fits, the list scrolls inside it, and "Done" stays reachable.

### M3c. Cancel dialog (ticket detail, staff)

Common: A, C, C5, D8, E, F6, G, H, I. Requirements R13.11 to R13.15, R23.12. Run it as admin or operations_admin, and once as a technician: the technician sees the same button.

- [ ] **Button.** In the "Change status" section a ticket that is Received or In progress shows "Cancel ticket…" / "ביטול קריאה…", read as a button that opens a dialog. A Resolved or Cancelled ticket shows no such button. The button is disabled while another status change is being sent.
- [ ] **Open.** Activating it opens a dialog; the screen reader announces a dialog titled "Cancel ticket" / "ביטול קריאה" and **focus goes to the reason field**. Content behind the dialog cannot be reached (C5). The ticket number is read left to right inside the sentence.
- [ ] **Reason field.** "Reason for the cancellation (required)" / "סיבת הביטול (חובה)" is a visible label read on focus, followed by the hint "Up to 1000 characters. The resident sees this text." and the counter. The field refuses typing beyond 1000 characters. The required marking is text (I3).
- [ ] **Required reason.** Activate "Cancel the ticket" / "ביטול הקריאה" with the field empty or with only spaces. Nothing is sent and the ticket stays as it was. The field error "Enter the reason for the cancellation (up to 1000 characters)." / "הזינו את סיבת הביטול (עד 1000 תווים)." shows next to the field, is read when the field has focus, and **focus moves to the field**. The typed text is still there.
- [ ] **Back and Escape.** "Back" / "חזרה" and Escape close the dialog, send nothing and change nothing. Focus returns to the "Cancel ticket…" button.
- [ ] **One request.** Double activation of the confirm button (also Enter in the button) sends **one** request. While it is pending the button reads "Cancelling…" / "מבטל…", the field and both buttons are disabled, Escape does nothing, and focus sits on the dialog and is not lost to the page behind.
- [ ] **Success.** The dialog closes, the status shows as "Cancelled" / "בוטלה" as text, **focus moves to the "Change status" heading** (the button that opened the dialog is gone), and "Ticket <n> was cancelled." / "קריאה <n> בוטלה." is read (live region). The treatment history ends with an entry that shows the reason and the label "Cancelled by <username>" / "בוטלה על ידי <username>".
- [ ] **Ticket changed meanwhile.** With the same ticket open in a second window, resolve or cancel it there, then confirm the cancel in the first window. The dialog closes, the message "The action "Cancel ticket" on ticket <n> failed." and "The ticket status changed in the meantime. The current status is shown." is read at once (alert), and the page shows the current status.
- [ ] **Other failures** (sign in again in another tab so the token is refused, or go offline). The dialog stays open with the typed reason, "The ticket could not be cancelled." is read at once (alert) and focus moves to that message.
- [ ] Target size (G), contrast of the danger button and the error text (H), and 200 % text (F6): the dialog scrolls inside itself and both buttons stay reachable.

### M4. Customers (`/tickets/customers`)

- [ ] `h1` "Customers" / "דיירים". "New customer" button, search field "Search by name or phone" (inside a search landmark), the "Show" filter (all, active only, inactive only) and the table with headers.
- [ ] Row buttons are read with the customer's name, for example "Edit, <name>", "Deactivate, <name>", "Reset password, <name>".
- [ ] State (Active / Inactive) is text.
- [ ] **Dialogs** (new customer, edit, deactivate, reactivate, reset password): run C5. The confirmation text names the customer. After the action, a status message is read ("The customer was added.", "The password was reset to 1234…").
- [ ] The customer form's City field is a **select** labelled "Settlement" / "ישוב" while at least one settlement is active (with the choice "No settlement" / "ללא ישוב"). A deactivated current settlement shows as "<name> (inactive)" / "<שם> (לא פעיל)". A customer with only a text city shows "Current city: <text>" / "ישוב נוכחי: <טקסט>" as help text. With no active settlement the field is a text box.
- [ ] Phone field has a label, the hint "10 digits starting with 0…", and an error message linked to the field when invalid ("This phone number is already registered to another customer." for a duplicate).

### M5. Reports (`/tickets/reports`)

- [ ] `h1` "Service ticket reports" / "דוחות קריאות שירות". The filter form (From date, To date, Settlement, Category, "Show report") has labels on every field.
- [ ] The new filters "Part replaced" / "חלק הוחלף" (Any, Yes, No, or one part; an inactive part shows "<name> (inactive)") and "Settlement" / "ישוב" (All settlements, or one) have labels, can be changed with the keyboard, and the report still follows the full set of filters. The table has a "Parts replaced" / "חלקים שהוחלפו" column.
- [ ] Results (Total tickets, Open tickets, By status, By category, the ticket table) are read in a logical order. The table has headers. Ticket links read "Open ticket <n>".
- [ ] A report error reads "Could not load the report." at once and **the filters stay filled in**.
- [ ] An empty result reads "No tickets match the filters.".
- [ ] "Loading…" is announced while the report loads.

### M6. Categories, field labels, form options (`/tickets/settings/...`)

- [ ] Navigation: under "System settings" / "הגדרות המערכת" the entries "Issue categories", "Field labels", "Form options", "Settlements", "Replaceable parts", "Branding" and "Notifications" are present for admin and operations_admin only, and absent for a technician. The four newer pages are checked in M9 to M12.
- [ ] **Categories** (`/tickets/settings/categories`): table of categories with Hebrew name, English name and state (Active / Inactive) as text. "Add category" opens a dialog (C5) with labeled fields "Name in Hebrew", "Name in English" and the hint "1 to 60 characters". Deactivate, reactivate and delete buttons are read with the category name. The delete dialog names the category. The result text ("The category was saved.", "The category was deactivated, not deleted, because tickets use it.", and so on) is read as a status message. Try to deactivate the last active category: the error "The last active category cannot be deactivated or deleted…" is read at once.
- [ ] **Field labels** (`/tickets/settings/labels`): each field has a label and the two inputs "Label in Hebrew" / "Label in English" with the hint "1 to 60 characters". Saving reads "The labels were saved.". An invalid value shows an error linked to its field.
- [ ] **Form options** (`/tickets/settings/options`): the two checkboxes ("The issue description is required", "Allow a photo on a ticket") have labels and can be toggled with Space. The help text is read. Saving reads "The settings were saved.". After you change "The issue description is required", open the portal form (P4) and check that "(required)" appears or disappears on the Description label.

### M7. Not authorized

- [ ] A staff user with a role outside the three allowed roles (or a signed-in resident who opens a `/tickets` address) sees `h1` "Not authorized" / "אין הרשאה" and the text "You are not authorized to view this screen." The page shows **no ticket data**.
- [ ] The links on this page are reachable with the keyboard and read with meaningful names.
- [ ] A technician who opens `/tickets/settings/categories` sees "Screen not available" / the matching Hebrew text, not the configuration.
- [ ] With the flag off, a technician sees "The service ticket system is unavailable" with only a sign-out button.
- [ ] A signed-out user who opens a `/tickets` address goes to the console sign-in and returns to the address after signing in.

### M5e. Export to Excel (`/tickets/reports`)

Common: A, C, D8, E, F, H. Requirement R31.6, R31.1 to R31.5.

- [ ] The button "Export to Excel" / "ייצוא ל-Excel" is next to the filters, reachable by keyboard, and has the name read by the screen reader. It is available for every staff role (a technician too).
- [ ] **Busy state.** Press it with filters set. While the file is prepared, the button is **disabled** and announced as busy, and a second press does nothing. The filters stay filled in.
- [ ] **Status announcement.** "Preparing the file…" / "מכינים את הקובץ…" is read without moving focus, then "The file was downloaded." / "הקובץ הורד." when the browser has saved the file.
- [ ] **Error announcement.** Make the export fail (for example switch the machine offline, or use filters that match more than 10,000 tickets in a test system). The error is read **at once** ("Could not prepare the file. Try again." / "לא ניתן היה להכין את הקובץ. נסו שוב.", or for too many tickets "The report has too many tickets to export. Narrow the filters." / "בדוח יש יותר מדי קריאות לייצוא. צמצמו את הסינון."), the button works again, and the filters are unchanged.
- [ ] **Downloaded file.** The file is named `service-tickets-report-<YYYYMMDD>.xlsx`. Open it in **Excel**: no repair prompt, a header row, one row per ticket matching **all** the filters (not only the visible page), typed number and date cells.
- [ ] **Hebrew.** Export once with the console in Hebrew: the sheet is **right to left** (column A at the right edge), Hebrew headers, status and part names are in Hebrew and read correctly. Export once in English: the sheet is left to right with English headers.
- [ ] A cell that starts with `=`, `+`, `-` or `@` (use a customer name such as `=1+1` on the test system) shows as text with the typed characters and is not calculated.
- [ ] The file holds names and phone numbers: handle and delete it as personal data (see the runbook, 12.12).

### M8. Staff New ticket (`/tickets/list/new`)

Common: A, C, D4, D8, E, F, H, I. Requirement R23.12.

- [ ] `h1` "New ticket" / "קריאה חדשה". Step 1 is the customer picker "Choose the customer" / "בחירת הדייר": the search box "Search by name or phone" / "חיפוש לפי שם או טלפון" has a label and a hint, the count "Matching customers: N" / "דיירים תואמים: N" is read as a status message after each search, the results are a labelled list ("Matching customers"), and each customer can be chosen with the keyboard. "No active customer matches the search." and the load error are read.
- [ ] After choosing, **focus moves to the "Customer" / "דייר" heading**, the customer shows as text with the button "Change customer" / "החלפת דייר" (which returns focus to the search box), and the ticket form shows with the customer's details filled in. The form fields, the settlement choice (P4s applies), the photo control, the Urgent checkbox and the errors work as in P4 and P4e, including focus to the first failing field.
- [ ] A refusal that cannot confirm the ticket was created reads "We could not confirm that the ticket was created…" at once.
- [ ] After a successful send you reach the new ticket's detail page (`/tickets/list/<number>`), and the screen reader starts at its heading.

### M9. Settlements (`/tickets/settings/localities`)

Common: A, C, C5, D8, E, F, H, I. Requirement R30.1. Works as the Issue categories screen of M6.

- [ ] Only admin and operations_admin see the entry "Settlements" / "ישובים" under "System settings". A technician who types the address sees the "not available" screen (M7) and no list or controls.
- [ ] `h1` "Settlements" / "ישובים". The table lists active and inactive settlements with the Hebrew name, the English name and the state "Active" / "Inactive" as text.
- [ ] "Add settlement" / "הוספת ישוב" opens a dialog (C5) with labelled fields "Name in Hebrew", "Name in English" and the hint "1 to 100 characters". A duplicate name shows the error linked to the field. Success reads "The settlement was added." / "הישוב נוסף.".
- [ ] Deactivate, reactivate and delete buttons are read with the settlement name ("Deactivate: <name>"). The delete dialog names the settlement and says that a used settlement is deactivated instead. The result text ("The settlement was deleted." or "The settlement was deactivated, not deleted…") is read as a status message. A failed row action reads its error at once.
- [ ] "There are no settlements." is shown for an empty list, and a load error shows a retry.

### M10. Replaceable parts (`/tickets/settings/parts`)

Same checks as M9 with the part texts. Requirement R29.6.

- [ ] Entry "Replaceable parts" / "חלקים להחלפה" under "System settings", for admin and operations_admin only. A technician cannot reach the screen and cannot add a part (the technician only chooses parts in M3p).
- [ ] The dialog fields have the hint "1 to 60 characters". Messages: "The part was added.", "The part was deactivated, not deleted, because tickets use it." and so on, read as status messages. State is text.

### M11. Branding (`/tickets/settings/branding`)

Common: A, C, D8, E, F, G (informative), H, I. Requirements R28.1, R28.2.

- [ ] Entry "Branding" / "לוגו ושם החברה" under "System settings", for admin and operations_admin only. A technician sees the "not available" screen.
- [ ] `h1` "Branding" / "לוגו ושם החברה". The field "Company name" / "שם החברה" has a label and the hint "1 to 100 characters. It is shown as plain text.".
- [ ] **File upload.** The file control "Logo" / "לוגו" has a visible label that the screen reader reads, and the hint ("A JPEG, PNG or WebP image of up to 1 MB…") is read after it. It can be opened with Enter or Space and a file chosen without a mouse. After choosing, the file name and size are shown as text ("<name> (<size>)") and a preview with the text alternative "Preview of the chosen logo" / "תצוגה מקדימה של הלוגו שנבחר" appears. "Clear the chosen file" / "ביטול הקובץ שנבחר" removes it and keeps focus on a sensible control.
- [ ] A file that is too large or not an image shows a warning in text ("This file is larger than 1 MB…", "This file is not a JPEG, PNG or WebP image…") that is read when it appears. The server refusal (`logo_too_large`, `invalid_logo_type`, `logo_dimensions_too_large`) is read at once and the entered name stays.
- [ ] The current logo shows with the text alternative "The current logo" / "הלוגו הנוכחי", or "No logo is set." / "לא הוגדר לוגו." as text. "Loading the logo…" and a load error are read.
- [ ] "Remove the logo" / "הסרת הלוגו" and "Remove the name" / "הסרת השם" are buttons with clear names. After pressing one, the text "The logo will be removed when you save." / "הלוגו יוסר בעת השמירה." (or the name equivalent) is shown and read, and "Keep the current logo" / "השארת הלוגו הנוכחי" undoes it.
- [ ] Saving with no change reads "There are no changes to save." Saving reads "The branding was saved." / "הלוגו והשם נשמרו." as a status message. After saving, open P4b to confirm the header.

### M12. Notifications (`/tickets/settings/notifications`)

Common: A, C, D8, E, F, G (informative), H, I. Requirements R32.9 and R32.10 to R32.12 (Telegram chats).

- [ ] Entry "Notifications" / "התראות" under "System settings", for admin and operations_admin only. A technician sees no entry and the "not available" screen at the address.
- [ ] `h1` "Notifications" / "התראות". The page loads with the stored addresses and Telegram chat ids in the first inputs of their groups and the stored mode chosen. "Loading…" is read while it loads, and a load error is read with a retry button.
- [ ] **Address group.** The three inputs are inside a group named "E-mail addresses" / "כתובות דוא״ל" (the screen reader reads the group name and its hint "Up to 3 addresses…" when focus enters it). Each input has a visible label read on focus: "E-mail address 1" to "E-mail address 3" / "כתובת דוא״ל 1" to "3". Each is announced as an e-mail edit field. The text is typed left to right in the Hebrew screen too, and an address is read letter by letter, not reordered (E).
- [ ] The inputs do not offer saved browser addresses (autocomplete off), a phone keyboard shows the e-mail layout, and typing stops at 254 characters.
- [ ] **Telegram group.** Three inputs inside a group named "Telegram chats" / "צ׳אטים בטלגרם" (the screen reader reads the group name, its hint "Up to 3 chats…" and the help text when focus enters it). Each input has a visible label read on focus: "Telegram chat 1" to "Telegram chat 3" / "צ׳אט בטלגרם 1" to "3". The text is typed left to right in the Hebrew screen too, and a negative id such as -1001234567890 is read with its minus sign (E). The inputs do not offer saved entries (autocomplete off) and typing stops at 20 characters. The help text explains BotFather, adding the bot to the group, that a group id is a negative number, that nothing is sent while the bot token is not configured on the server, and that the message never includes the resident's phone number or name.
- [ ] **Mode group (shared).** The two options are a radio group named "Send a notification for" / "שליחת התראה על" (one choice for e-mail, Telegram and browser alerts), with the options "Every new ticket" / "כל קריאה חדשה" and "Urgent tickets only" / "קריאות דחופות בלבד". The arrow keys move between them, the chosen one is announced as selected, and the choice is not shown by colour alone (I). Each has a target of at least 44 px (G7).
- [ ] The help line "This choice applies to e-mail, Telegram and browser alerts. Nothing is sent by e-mail while no address is entered. The residents' phone numbers and names are never included in the e-mail." is read after the controls, and again as the description of the Save button.
- [ ] **Saving.** One press sends one request: the button is disabled and reads "Saving…" / "שומר…" and a second press does nothing. Saving reads "The notification settings were saved." / "הגדרות ההתראות נשמרו." as a status message. An address typed in capitals or with spaces comes back trimmed and in lower case, and a repeated address shows once. Clearing all six inputs and saving is accepted (e-mail and Telegram are off). A chat id typed with spaces comes back trimmed.
- [ ] **Errors.** Enter `not-an-address` and save: the message "Error: Enter a valid e-mail address, for example name@example.com." appears once under the group, is read at once, the filled inputs are announced as invalid and are described by the message, and focus moves to the first of them. Enter 4 different addresses: "Error: Enter at most 3 e-mail addresses." in the same way. The typed text stays. Enter `abc` in a Telegram chat and save: "Error: Enter a Telegram chat id: a whole number, for example 123456789 (a group id starts with a minus sign)." appears once under the Telegram group, the filled chat inputs are announced as invalid and described by the message, and focus moves to the first of them; 4 different ids give "Error: Enter at most 3 Telegram chats." in the same way (the screen has three inputs, so this one is checked by the API only). Typing in an input removes the message of its group. The message is not shown by colour alone (I), and a refusal of the whole form (server down) is read as an alert.
- [ ] 200 % text size (F): the six inputs and the radio options stay readable and nothing overlaps or is cut; the form is one column at 320 px.


### M13. Browser alerts toggle (management top bar, every staff role)

Common: A, C, D8, E, F, G (informative), H, I. Requirements R32.16 to R32.21.

- [ ] The control is in the top bar next to the language toggle for admin, operations_admin **and technician**. In a supported browser it is a button named "Browser alerts: Off" / "התראות בדפדפן: כבוי" or "Browser alerts: On" / "התראות בדפדפן: פעיל"; the screen reader announces it as a toggle button, pressed or not pressed (`aria-pressed`), and the state is not shown by colour alone (I).
- [ ] Opening the page never shows a permission prompt. The prompt appears only after pressing the button. While the change is in progress the button is disabled.
- [ ] Pressing it, allowing notifications and waiting: the button reads "On" and the browser keeps the subscription after a reload. Pressing it again reads "Off". The state is per browser: another browser or device of the same user starts "Off".
- [ ] A failure (server refusal, no push service) is read as an alert next to the control and the button stays "Off". The text is the text of the error code (en and he).
- [ ] **Denied.** After blocking notifications for the site, the control shows no button and a status line that says how to allow them again in the browser site settings and reload.
- [ ] **Unsupported browser.** A status line says the browser cannot show alerts; there is no dead button.
- [ ] **iPhone or iPad in Safari (not on the Home Screen).** A status line says to add the site to the Home Screen first. After adding it and opening it from the Home Screen the button appears.
- [ ] **Server push not configured.** A disabled button "Browser alerts" with the line "Browser alerts are not set up on the server." read as its description.
- [ ] A notification for an urgent ticket stays on screen until dismissed and its title starts with the urgent marker; a normal one uses the device sound and vibration. Pressing it opens (or focuses) the ticket page `/tickets/list/<n>`; if the page needs a sign-in, the sign-in screen is shown first.
- [ ] The notification text never contains the resident's phone number, name or description (title, ticket number and city only).
- [ ] 200 % text size (F) and 320 px width: the status line wraps under the button and nothing overlaps or is cut. The button has a target of at least 44 px (G7).

### M14. Apartment history (Reports, `/tickets/reports?view=apartment`) and Issue history (ticket detail dialog)

Common: A, C, D8, E, F, H, I; the dialog also the dialog checks of M8. Requirements R33.1 to R33.5, R23.12.

- [ ] The two links above the Reports screen ("Ticket report", "Apartment history") are real links; the current one has `aria-current="page"` and is not told by colour alone. The apartment view has its own heading level 1.
- [ ] The search has a role "search" with a name. The settlement select (or, without a settlement list, the city text field) and the Apartment field each have a visible label tied with `for`. The Apartment field takes up to 20 characters so an older value such as `12א` can be searched.
- [ ] Enter in a field and the Search button send one request. An empty settlement or apartment sends nothing and shows the message beside the fields; the fields are `aria-invalid` and described by the message, which is read as an alert.
- [ ] The result is a table with a caption and column headers; the ticket number is a link that names the ticket ("Open ticket 10001"); the urgent marker is the text "SOS" and the status is its text; replaced parts are names in the language of the screen.
- [ ] No result reads "No tickets were found for this apartment." (no empty table). A load error is an alert with a retry button that repeats the request. Paging has Previous and Next with a range text; the disabled button is not in the tab order.
- [ ] After a reload the settlement, apartment and page are still in the fields and the table (they are in the address).
- [ ] **Issue history on the ticket.** Every staff role, the technician included, has the button "Issue history" / "היסטוריית תקלות" on the ticket page. It opens a modal dialog named by its title; focus moves to the Close button, Tab and Shift+Tab stay inside, Escape closes it and focus returns to the button.
- [ ] The dialog says "Loading" while it reads, shows an error with a retry button on failure, and "No other tickets for this apartment" / "אין קריאות נוספות לדירה זו" when there is none. A ticket link closes the dialog and opens that ticket.
- [ ] Hebrew right to left: ticket numbers, dates and apartment numbers keep their reading order inside the table. 200 % text size (F) and 320 px width: the table scrolls inside its wrapper and nothing is cut.
- [ ] The Apartment field of the customer form and of the staff new-ticket form shows the numeric keypad on a phone, takes digits only and at most 6; a stored value with letters is shown as it is.
---

## 6. Management and portal: shared checks to repeat on every screen above

For quick reference, the matrix below shows which common procedures apply to which screens. Do each applicable procedure once per screen, language and browser.

| Procedure | Portal screens | Management screens |
|---|---|---|
| A. Desktop screen reader | all | all |
| B. Mobile screen reader | all | notes only |
| C. Keyboard | all | all |
| D. Live regions | as listed in each row | D8 |
| E. RTL / LTR | all | all |
| F. 200 % text, four widths | all | 1280 and 1920 required, 320 and 768 as notes |
| G. 44 px targets | all | notes only (G7) |
| H. Contrast | all | all |
| I. No colour alone | all | all |

---

## 7. Cross-screen portal checks

- [ ] **X1 Footer link everywhere.** Every portal screen (P1 to P8) has the "Accessibility statement" / "הצהרת נגישות" link in the footer.
- [ ] **X2 No link to the console.** No portal screen contains a link to a Management or Hours console screen.
- [ ] **X3 Language is remembered.** Switch language, reload the page: the chosen language stays. With browser storage blocked (private mode, or storage disabled), the portal still works in Hebrew by default and the switch works for the session.
- [ ] **X4 Heading focus on navigation.** After you open a different screen through a link, the screen reader starts at the new screen's `h1` (A2).
- [ ] **X5 Sign out.** "Sign out" / "התנתקות" is reachable and returns to the sign-in screen with focus on a sensible element.
- [ ] **X6 Bookmarked address.** Open `/service/tickets/<n>` signed out. After sign-in (and change of password if needed) you land on that ticket.
- [ ] **X7 Same host.** In the developer tools, Network, confirm that every request goes to the portal's own host (no font, script, style or image from another host).

---

## 8. Requirement trace

| Requirement | Where it is checked |
|---|---|
| R23.1 labels and required marking | P1, P2, P4, P4e (A7), M4 to M6, I3 |
| R23.2 error linked to field | P4e, P1, P2 |
| R23.3 keyboard, no trap, focus visible, reading order | C1 to C8, E6, all screens |
| R23.4 contrast in real rendering | H1 to H9 |
| R23.5 not colour alone | I1 to I6 |
| R23.6 photo text alternatives | P4 (preview), P6, M3 |
| R23.7 200 % text, 320 to 1920 px | F1 to F6 |
| R23.8 44 by 44 px targets | G1 to G7 |
| R23.9 language switch: html lang, focus stays, accessible name | C7, D1, E1, E2 |
| R23.10 accessibility statement on every screen | P7, X1 |
| R23.11 manual checklist on each listed screen, one desktop and one mobile screen reader | sections 4 and 11 |
| R23.12 Management labels, keyboard, status text | M1 to M7 |
| R23.13 focus to the first failing field | P4e |
| R23.14 non-field messages announced | D1 to D5, D8 |
| R23.15 30 s reload keeps focus, scroll, input; announce only changed status | D6, D7, P3, M1 |
| R28.3, R28.4, R28.7 branding header: logo alt text equals the company name, nothing rendered when unset, name as plain text | P4b, M11 |
| R28.1, R28.2 Branding screen and logo upload | M11 |
| R32.9 to R32.12 Notifications screen (addresses, Telegram chats, shared mode, errors at the group) | M12 |
| R32.16 to R32.21 Browser alerts toggle, states and the notification (denied, unsupported, iPhone, not configured) | M13 |
| R33.1 to R33.5 Apartment history in Reports, Issue history dialog on the ticket, numeric Apartment field | M14 |
| R29.4, R29.5 Resolve form, parts selection dialog, `?resolve=1` from the list | M3r, M3p, M2 |
| R13.12 to R13.15 staff cancel with a reason, and the resident sees the reason | M3c, P6 |
| R29.6, R30.1 Replaceable parts and Settlements screens | M9, M10 |
| R30.8 settlement dialog: focus trap, Escape, focus return, labelled search, match count | P4s, M8 |
| R31.6 Export to Excel: busy state, status and error messages, file opens in Excel, Hebrew right to left | M5e |

---

## 9. Order of work with the automated scan

The automated scan (`npm run test:a11y` from `frontend/`, task 25.2) must pass before this manual pass counts. Run it first. This checklist does not replace it and the scan does not replace this checklist.

---

## 10. Notes

- **N1. The pass is a manual task for the user.** The agent that wrote this file did not run it. Someone with the assistive technology and real devices has to complete sections 4 to 7 and fill in section 11 before acceptance.
- **N2. Formal audit.** A formal IS 5568 audit is outside this spec (R23). A pass of this checklist supports the statement on the accessibility page but does not certify conformance.
- **N3. Last-updated date.** The accessibility statement shows a fixed date from the locale file (`a11y.statement.lastUpdatedDate`, the same text in both languages, currently `22/11/2026`). On the day of acceptance confirm that this date is the true date of the last change to the statement. If it is not, correct it in both `service.json` locale files and re-test P7.
- **N4. Contact details.** By user decision (task 30.19) the portal shows no accessibility contact, neither on the statement nor in the footer, although the Israeli accessibility regulations expect contact details in the statement. The setting `SERVICE_ACCESSIBILITY_CONTACT` stays (the flag-on deploy pre-flight still requires it) and `/api/features` still returns it, but nothing displays it (R23.10).
- **N5. Hebrew voice.** If a Hebrew speech voice is not available on the test device, Hebrew screen reader results are only partial. Note it in section 11.
- **N6. Management screens.** Management has no target size or mobile screen reader requirement in R23. Items G7 and the Management part of B are informative.
- **N7. Browsers.** Items marked [all browsers] (F) and the visual checks (G, H) can differ between browsers. Record the browser for each line.
- **N8. When a step cannot be done.** If a step cannot be done (for example no ticket can be created because no category is active), fix the precondition and repeat. Do not mark it passed.
- **N9. Round-two screens (change requests 28 to 31).** P4s, P4b, M3r, M3p, M5e and M8 to M12 were added with the settlement list, the branding, the Resolve form and the Excel export. They need the round-two data of section 1.1 and Excel (or LibreOffice) for M5e. The export file contains customer names and phone numbers: delete the downloaded test file when the pass is finished.

---

## 11. Recording block

Fill in one block per tester session. Copy the block for each combination of assistive technology and browser.

### 11.1 Session

| Field | Value |
|---|---|
| Tester name | |
| Date (DD/MM/YYYY) | |
| Build or version tested (commit or release) | |
| Environment address | |
| Flag `SERVICE_TICKETS_ENABLED` | on / off |
| Operating system and version | |
| Browser and version | |
| Desktop screen reader and version (NVDA / JAWS / VoiceOver) | |
| Mobile screen reader and version (TalkBack / VoiceOver) | |
| Phone model and OS version | |
| Hebrew voice available | yes / no |
| Languages tested | he / en / both |
| Widths tested for 200 % text | 320 / 768 / 1280 / 1920 |
| Overall result | pass / fail |

### 11.2 Result per screen and language

Write **P** (pass), **F** (fail) or **N/A** with a reason in the notes column. Put every failed step in the issue tracker and write the link in the last column.

| Screen | Lang | Desktop SR (A) | Mobile SR (B) | Keyboard (C) | Live regions (D) | RTL/LTR (E) | 200 % text 320 / 768 / 1280 / 1920 (F) | 44 px (G) | Contrast (H) | Not by colour (I) | Notes | Issue links |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P1 Sign-in | he | | | | | | | | | | | |
| P1 Sign-in | en | | | | | | | | | | | |
| P2 Change password | he | | | | | | | | | | | |
| P2 Change password | en | | | | | | | | | | | |
| P3 List with tickets | he | | | | | | | | | | | |
| P3 List with tickets | en | | | | | | | | | | | |
| P3e List, empty | he | | | | | | | | | | | |
| P3e List, empty | en | | | | | | | | | | | |
| P4 New ticket form | he | | | | | | | | | | | |
| P4 New ticket form | en | | | | | | | | | | | |
| P4e Form with errors | he | | | | | | | | | | | |
| P4e Form with errors | en | | | | | | | | | | | |
| P4s Settlement dialog | he | | | | | | | | | | | |
| P4s Settlement dialog | en | | | | | | | | | | | |
| P4b Branding header | he | | | | | | | | | | | |
| P4b Branding header | en | | | | | | | | | | | |
| P5 Confirmation | he | | | | | | | | | | | |
| P5 Confirmation | en | | | | | | | | | | | |
| P6 Detail with photo | he | | | | | | | | | | | |
| P6 Detail with photo | en | | | | | | | | | | | |
| P6n Detail without photo | he | | | | | | | | | | | |
| P6n Detail without photo | en | | | | | | | | | | | |
| P6c Cancel dialog | he | | | | | | | | | | | |
| P6c Cancel dialog | en | | | | | | | | | | | |
| P7 Accessibility statement | he | | | | | | | | | | | |
| P7 Accessibility statement | en | | | | | | | | | | | |
| P8 Not found / unavailable | he | | | | | | | | | | | |
| P8 Not found / unavailable | en | | | | | | | | | | | |
| M1 Dashboard | he | | n/a | | | | | n/a | | | | |
| M1 Dashboard | en | | n/a | | | | | n/a | | | | |
| M2 Ticket list | he | | n/a | | | | | n/a | | | | |
| M2 Ticket list | en | | n/a | | | | | n/a | | | | |
| M3 Ticket detail | he | | n/a | | | | | n/a | | | | |
| M3 Ticket detail | en | | n/a | | | | | n/a | | | | |
| M4 Customers | he | | n/a | | | | | n/a | | | | |
| M4 Customers | en | | n/a | | | | | n/a | | | | |
| M5 Reports | he | | n/a | | | | | n/a | | | | |
| M5 Reports | en | | n/a | | | | | n/a | | | | |
| M6 Categories | he | | n/a | | | | | n/a | | | | |
| M6 Categories | en | | n/a | | | | | n/a | | | | |
| M6 Field labels | he | | n/a | | | | | n/a | | | | |
| M6 Field labels | en | | n/a | | | | | n/a | | | | |
| M6 Form options | he | | n/a | | | | | n/a | | | | |
| M6 Form options | en | | n/a | | | | | n/a | | | | |
| M7 Not authorized | he | | n/a | | | | | n/a | | | | |
| M7 Not authorized | en | | n/a | | | | | n/a | | | | |
| M3r Resolve form | he | | n/a | | | | | n/a | | | | |
| M3r Resolve form | en | | n/a | | | | | n/a | | | | |
| M3p Parts dialog | he | | n/a | | | | | n/a | | | | |
| M3p Parts dialog | en | | n/a | | | | | n/a | | | | |
| M3c Cancel dialog (staff) | he | | n/a | | | | | n/a | | | | |
| M3c Cancel dialog (staff) | en | | n/a | | | | | n/a | | | | |
| M5e Reports filters and export | he | | n/a | | | | | n/a | | | | |
| M5e Reports filters and export | en | | n/a | | | | | n/a | | | | |
| M8 Staff new ticket | he | | n/a | | | | | n/a | | | | |
| M8 Staff new ticket | en | | n/a | | | | | n/a | | | | |
| M9 Settlements | he | | n/a | | | | | n/a | | | | |
| M9 Settlements | en | | n/a | | | | | n/a | | | | |
| M10 Replaceable parts | he | | n/a | | | | | n/a | | | | |
| M10 Replaceable parts | en | | n/a | | | | | n/a | | | | |
| M11 Branding | he | | n/a | | | | | n/a | | | | |
| M11 Branding | en | | n/a | | | | | n/a | | | | |
| M12 Notifications | he | | n/a | | | | | n/a | | | | |
| M12 Notifications | en | | n/a | | | | | n/a | | | | |
| M13 Browser alerts | he | | n/a | | | | | n/a | | | | |
| M13 Browser alerts | en | | n/a | | | | | n/a | | | | |
| M14 Apartment history and Issue history | he | | n/a | | | | | n/a | | | | |
| M14 Apartment history and Issue history | en | | n/a | | | | | n/a | | | | |

### 11.3 Cross-screen checks

| Item | Result (P / F) | Notes | Issue link |
|---|---|---|---|
| X1 Footer link everywhere | | | |
| X2 No link to the console | | | |
| X3 Language remembered, storage blocked | | | |
| X4 Heading focus on navigation | | | |
| X5 Sign out | | | |
| X6 Bookmarked address | | | |
| X7 Same host only | | | |

### 11.4 Sign-off

| Field | Value |
|---|---|
| Failed items still open | |
| Decision (accept / accept with known limitations / reject) | |
| Known limitations to add to the accessibility statement | |
| Signed by | |
| Date | |
