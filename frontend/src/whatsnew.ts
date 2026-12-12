// "What's new" after an update (maintainer request, 2026-10-02): one entry per release with
// something people will notice, newest first. Every release that adds or changes a feature
// adds an entry here, with the user guide (CLAUDE.md). Shown once per person: the app remembers
// the newest version they've seen.
import { useSyncExternalStore } from 'react'

/** Things a tour step or a "What's new" item can set up right there. */
export type Action = 'calendar' | 'chores' | 'home-screen' | 'push' | 'notification-settings' | 'presence' | 'projects' | 'messages' | 'invite' | 'suppliers' | 'assets' | 'ai'

export type Item = {
  title: string
  text: string
  steps?: string[] // the short tutorial
  action?: Action
  guide?: string // a page of the user guide (Help)
  shot?: string // a screenshot from the guide (docs/user-guide/screens/)
}

export type Release = { version: string; date: string; items: Item[] }

export const RELEASES: Release[] = [
  {
    version: '0.5.10',
    date: '2026-12-11',
    items: [
      {
        title: 'AI apps can add files',
        text: 'Claude can add files to a project or a list item, like a manual it found or a photo you gave it. Each file goes through the usual checks and shows on the AI page with Undo.',
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.9',
    date: '2026-12-11',
    items: [
      {
        title: 'AI apps can do big clean-ups',
        text: 'Claude can now delete or finish up to 50 things in one go, so it doesn\'t hit "Too many calls". For testing, you can turn an app\'s rate limit off for 1 or 24 hours: Account, Connected AI apps, Developer.',
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.8',
    date: '2026-12-11',
    items: [
      {
        title: 'AI apps remember what earlier chats made',
        text: 'A new chat with Claude can look up what AI apps did before: what they added, changed or moved, and the suggestions still waiting for you. So it doesn\'t make the same project or task twice.',
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.7',
    date: '2026-12-11',
    items: [
      {
        title: 'AI apps notice duplicates',
        text: 'When Claude makes a project, task or note you already have, PlanHaven tells it, and it asks you whether to keep both, move things or delete the old ones. After copying or merging, it asks whether to remove the originals.',
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.6',
    date: '2026-12-11',
    items: [
      {
        title: 'AI apps can move tasks and notes',
        text: 'Ask Claude to move a task or a note to another project, for example when you merge two projects. It moves instead of copying, so nothing is left behind twice. A task keeps its notes, due date and done state, and the list items it needs come along.',
        steps: ['In Claude, ask: "move the task Fit the shelf to the Garage project".', 'To undo it, open AI and tap Undo next to the move.'],
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.5',
    date: '2026-11-25',
    items: [
      {
        title: 'Active, Done, Archived and Trash tabs',
        text: 'The projects list now has tabs: what you\'re working on, what\'s done, what\'s put away, and projects you deleted in the last 30 days, which you can restore.',
        steps: ['Open Projects and pick a tab at the top.', 'Change a project\'s stage to Done or Archived to move it to that tab.', 'In Trash, tap Restore to bring a deleted project back.'],
        action: 'projects',
        guide: 'projects',
        shot: 'projects',
      },
    ],
  },
  {
    version: '0.5.4',
    date: '2026-11-25',
    items: [
      {
        title: 'Folders for your projects',
        text: 'Keep a long projects list tidy: put projects in folders, and folders in folders. Your folders are your own; nobody else\'s list changes.',
        steps: ['On Projects, type a name in New folder and tap Add folder.', 'Tap Move to folder on a project and pick the folder.', 'Open a folder to see its projects; the path at the top takes you back.'],
        action: 'projects',
        guide: 'projects',
        shot: 'projects',
      },
    ],
  },
  {
    version: '0.5.3',
    date: '2026-11-25',
    items: [
      {
        title: 'AI apps read long notes in full',
        text: 'Claude and other AI apps no longer stop reading a note or a task\'s notes after the first few thousand characters. They see the start of every long text in a project and open the whole of the ones they need.',
        action: 'ai',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.5.0',
    date: '2026-11-24',
    items: [
      {
        title: 'Sign in to the PlanHaven iPhone app',
        text: 'The PlanHaven app for iPhone and iPad now signs in on this site\'s own sign-in page, with a passkey if you use one, and stays signed in while you use it. Each device is listed under Signed-in apps in Account, where you can sign it out.',
        steps: ['In the app, tap Sign In.', 'Sign in as usual, then tap Sign in to confirm the device.', 'To sign a device out, open Account, then Signed-in apps.'],
        guide: 'account-and-security',
      },
    ],
  },
  {
    version: '0.4.1',
    date: '2026-10-14',
    items: [
      {
        title: 'Work on projects side by side with Claude',
        text: 'AI apps you allow to change things can now edit and delete tasks, notes, lists, quotes, costs, contacts and assets, and share with people in your household. Deleted things go to the Trash, and you can undo every change on the AI page. Apps already allowed to change things get this too.',
        steps: ['Open Account, then Connected AI apps.', 'Choose Suggest changes (you approve each one) or Make changes (you can undo each one).', 'In Claude, ask it to tidy up a project, fix a list or clear out finished tasks.'],
        action: 'ai',
        guide: 'ai-apps',
        shot: 'ai',
      },
    ],
  },
  {
    version: '0.4.0',
    date: '2026-10-04',
    items: [
      {
        title: 'Plan with Claude and other AI apps',
        text: 'Connect Claude to PlanHaven. It can read your projects, answer questions about them and help you plan. You choose whether it may only read, suggest changes for you to approve, or make changes you can undo. It can never delete anything.',
        steps: ['In Claude on a computer: Settings, Connectors, Add custom connector.', 'Type your PlanHaven address followed by /mcp and click Add, then Connect.', 'Choose what it may do and click Allow.'],
        action: 'ai',
        guide: 'ai-apps',
        shot: 'ai-connect',
      },
      {
        title: 'Approve or undo AI changes',
        text: 'Suggested changes wait on the new AI page until you approve them. Changes an app made are listed there too, each with Undo.',
        guide: 'ai-apps',
        shot: 'ai',
      },
      {
        title: 'Keep a project away from AI',
        text: 'Tick Local AI only at the bottom of a project you own, and AI apps can\'t see it at all.',
        guide: 'ai-apps',
      },
    ],
  },
  {
    version: '0.3.4',
    date: '2026-10-02',
    items: [
      {
        title: 'Your due dates in your calendar',
        text: 'Tasks with due dates, your chores and asset services coming due appear in your phone\'s calendar. Read-only, titles only unless you choose otherwise.',
        steps: ['In Account, under Calendar and iPhone Reminders, tap Make my calendar link.', 'Copy it.', 'On an iPhone: Settings, Calendar, Calendar Accounts, Add Account, Other, Add Subscribed Calendar; paste it.'],
        action: 'calendar',
        guide: 'calendar-and-reminders',
        shot: 'feeds',
      },
      {
        title: 'Lists in iPhone Reminders',
        text: 'Send a list to Reminders on your iPhone: tick items there and they\'re ticked here. It works through a small Shortcut you build once.',
        steps: ['Open a list, tap Edit, and under iPhone Reminders tap Send to Reminders.', 'Make a sync key in Account.', 'Build the PlanHaven sync Shortcut (the guide has every step).'],
        guide: 'calendar-and-reminders',
      },
    ],
  },
  {
    version: '0.3.3',
    date: '2026-10-02',
    items: [
      {
        title: 'Chores',
        text: 'Give a task to someone, once or on a repeat (bins every Tuesday at 7 pm). They get a reminder, and can be asked for a photo or a note that you approve or send back.',
        steps: ['Open a task on a project.', 'Tap Chore, choose who, when it is due and how often.', 'Choose the proof: none, a photo or a note.', 'Approve it under Chores when it is done.'],
        action: 'chores',
        guide: 'chores',
        shot: 'chore-form',
      },
      {
        title: 'Chores for people outside the project',
        text: 'Someone with a chore sees only that chore, not the rest of the project. Their chores are on Projects, under Chores.',
        guide: 'chores',
        shot: 'chores',
      },
    ],
  },
  {
    version: '0.3.2',
    date: '2026-10-02',
    items: [
      {
        title: 'A welcome tour, and this',
        text: 'New people get a short tour when they first sign in, and everyone sees what changed after an update. Both stay in Help.',
        guide: 'README',
      },
    ],
  },
  {
    version: '0.3.1',
    date: '2026-10-02',
    items: [
      {
        title: 'Messages',
        text: 'Write to anyone on your PlanHaven, one to one or in a named group.',
        steps: ['Tap Messages (on a phone, in the bottom bar).', 'Tap New message and pick someone, or New group.', 'Type, then tap Send.'],
        action: 'messages',
        guide: 'messages',
        shot: 'conversation',
      },
      {
        title: "Who's online",
        text: "A green dot shows who has PlanHaven open; otherwise it says when they were last here. You can hide yours.",
        action: 'presence',
        guide: 'messages',
      },
      {
        title: 'Contacts moved (on a phone)',
        text: 'Messages took its place in the bottom bar. Contacts and Suppliers are on Account.',
      },
    ],
  },
  {
    version: '0.3.0',
    date: '2026-10-02',
    items: [
      {
        title: 'Notifications',
        text: 'The bell tells you about things shared with you, tasks due today or overdue, asset services due and more.',
        guide: 'notifications',
        shot: 'notifications',
      },
      {
        title: 'Alerts on your phone',
        text: 'Get alerts even when PlanHaven is closed. On an iPhone, from the app added to the Home Screen.',
        steps: ['Turn on phone alerts below (or in Account).', 'Tap Allow when asked.', 'Send a test from Account to check.'],
        action: 'push',
        guide: 'notifications',
      },
      {
        title: 'Your choices and quiet hours',
        text: 'Choose what reaches your phone, what stays in the app, and hours without alerts.',
        action: 'notification-settings',
        guide: 'notifications',
        shot: 'notification-settings',
      },
    ],
  },
  {
    version: '0.2.19',
    date: '2026-10-02',
    items: [
      {
        title: 'Suppliers',
        text: 'Stores and parts suppliers have their own list, and list items can name a supplier and price.',
        action: 'suppliers',
        guide: 'contacts',
      },
      {
        title: 'Keeping assets serviced',
        text: 'Record odometer and hour readings and the maintenance schedule from the manual; PlanHaven shows what is due.',
        steps: ['Open an asset.', 'Under Service, add a reading and a schedule.', 'Tap Mark done when a service is done.'],
        action: 'assets',
        guide: 'assets',
        shot: 'asset-service',
      },
      { title: 'Archive notes', text: 'Done with a note? Archive it from its card; Restore brings it back.', guide: 'notes' },
    ],
  },
]

export const LATEST = RELEASES[0].version

function newer(a: string, b: string): boolean {
  const x = a.split('.').map(Number)
  const y = b.split('.').map(Number)
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] > y[i]
  return false
}

/**
 * Releases to show, all together (cumulative, maintainer request 2026-10-02): everything newer
 * than the last one seen; with none seen yet, everything since the account was made.
 */
export function unseen(seen: string | null, memberSince: string | null): Release[] {
  if (seen !== null) return RELEASES.filter((r) => newer(r.version, seen))
  if (memberSince === null) return RELEASES.slice(0, 1)
  const joined = memberSince.slice(0, 10)
  return RELEASES.filter((r) => r.date >= joined)
}

/** A brand-new account (made since the latest release) has no news to catch up on. */
export function isNewAccount(memberSince: string | null): boolean {
  return memberSince !== null && memberSince.slice(0, 10) >= RELEASES[0].date
}

// Opening the tour or "What's new" again from Help.
type Open = 'welcome' | 'whats-new' | null
let open: Open = null
const listeners = new Set<() => void>()
export function openTour(which: Open): void {
  open = which
  for (const l of listeners) l()
}
export function useOpenTour(): Open {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l) }, () => open)
}
