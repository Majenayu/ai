# Sunday Power Groups

First-pass build plan: **40 parent powers**, **1000 individually identifiable subpowers**.

Each row is one existing `list.txt` capability. Build one parent power as a plugin; expose its rows as independently enabled/disabled subpowers. The group boundaries are implementation batches, not a claim that every feature is already implemented.

The current plugin manager toggles whole plugins. Individual subpower toggles must be added to plugin manifests, the runtime registry, settings, and Powers UI before these groups provide per-feature control.

## Group index

| Parent power | Catalog section | Subpowers |
| --- | --- | ---: |
| [Daily Organizer & Memory](#personal-organizer) | PERSONAL ASSISTANT & ORGANIZER | 0001–0025 (25) |
| [Goals, Routines & Personal Admin](#goals-routines) | PERSONAL ASSISTANT & ORGANIZER | 0026–0050 (25) |
| [Home Life & Everyday Helpers](#home-everyday) | PERSONAL ASSISTANT & ORGANIZER | 0051–0075 (25) |
| [Family, Wellbeing & Home Care](#family-wellbeing) | PERSONAL ASSISTANT & ORGANIZER | 0076–0100 (25) |
| [Email, Messaging & Meetings](#email-meetings) | COMMUNICATION & SOCIAL | 0101–0125 (25) |
| [Notifications, Publishing & Speech](#notifications-publishing) | COMMUNICATION & SOCIAL | 0126–0150 (25) |
| [Relationships, Contacts & Community](#relationships-community) | COMMUNICATION & SOCIAL | 0151–0175 (25) |
| [Communication Automation & Voice Companion](#communication-companion) | COMMUNICATION & SOCIAL | 0176–0200 (25) |
| [Web Research, News & Public Information](#web-research) | RESEARCH, SEARCH & KNOWLEDGE | 0201–0225 (25) |
| [Product, Place & Visual Discovery](#discovery-search) | RESEARCH, SEARCH & KNOWLEDGE | 0226–0250 (25) |
| [Documents, Data & Science](#document-science) | RESEARCH, SEARCH & KNOWLEDGE | 0251–0275 (25) |
| [Knowledge, Learning & Reference](#knowledge-learning) | RESEARCH, SEARCH & KNOWLEDGE | 0276–0300 (25) |
| [Apps, Windows & File Automation](#desktop-files) | COMPUTER & SYSTEM CONTROL | 0301–0325 (25) |
| [Screen, Input & Device Controls](#screen-devices) | COMPUTER & SYSTEM CONTROL | 0326–0350 (25) |
| [Network, PC Health & Maintenance](#pc-health) | COMPUTER & SYSTEM CONTROL | 0351–0375 (25) |
| [Power, Diagnostics & Connected Devices](#power-browser) | COMPUTER & SYSTEM CONTROL | 0376–0400 (25) |
| [Coding, Debugging & Team Workflow](#coding-workflow) | DEVELOPER & ENGINEER | 0401–0425 (25) |
| [Documentation, APIs & Data Work](#api-data) | DEVELOPER & ENGINEER | 0426–0450 (25) |
| [Data, AI, Cloud & Performance](#ai-infrastructure) | DEVELOPER & ENGINEER | 0451–0475 (25) |
| [Architecture, Engineering & Assistant Building](#engineering-builder) | DEVELOPER & ENGINEER | 0476–0500 (25) |
| [Personal Network, Device & Account Audits](#device-account-audit) | CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY) | 0501–0525 (25) |
| [Malware, Web Defense & Security Learning](#malware-web-defense) | CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY) | 0526–0550 (25) |
| [Privacy, Integrity & Incident Response](#privacy-incident) | CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY) | 0551–0575 (25) |
| [Home Security, Safety Controls & Privacy](#home-security) | CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY) | 0576–0600 (25) |
| [Emergency Response & Incident Capture](#emergency-response) | SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL) | 0601–0625 (25) |
| [Evidence, Legal Help & Home Hazards](#evidence-legal) | SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL) | 0626–0650 (25) |
| [Home, Family & Personal Safety](#family-travel-safety) | SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL) | 0651–0675 (25) |
| [Travel, Fraud & Public Safety Follow-up](#public-safety-followup) | SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL) | 0676–0700 (25) |
| [Personal Devices, Travel & Price Alerts](#device-travel-tracking) | TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT) | 0701–0725 (25) |
| [Money, Usage & Health Metrics](#money-usage-health) | TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT) | 0726–0750 (25) |
| [Health, Household Inventory & Ownership](#health-home-inventory) | TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT) | 0751–0775 (25) |
| [Device, Work & Environment Tracking](#device-work-environment) | TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT) | 0776–0800 (25) |
| [Personal Finance & Small-Business Accounting](#personal-finance) | FINANCE, BUSINESS & CAREER | 0801–0825 (25) |
| [Business Planning, Marketing & Customers](#business-growth) | FINANCE, BUSINESS & CAREER | 0826–0850 (25) |
| [Business Delivery & Career Growth](#business-career) | FINANCE, BUSINESS & CAREER | 0851–0875 (25) |
| [Learning, Reporting & Financial Decisions](#learning-finance) | FINANCE, BUSINESS & CAREER | 0876–0900 (25) |
| [Health, Home Automation & Trip Planning](#health-home-travel) | HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN | 0901–0925 (25) |
| [Travel, Media & Creative Studio](#travel-media-creative) | HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN | 0926–0950 (25) |
| [Video, Home Projects & Learning](#video-home-learning) | HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN | 0951–0975 (25) |
| [Brain Games, Lifestyle & Local Services](#life-enrichment) | HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN | 0976–1000 (25) |

<a id="personal-organizer"></a>
## Daily Organizer & Memory

**Section:** PERSONAL ASSISTANT & ORGANIZER  
**Purpose:** Calendar, reminders, tasks, notes, and personal memory.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0001 | Personal Assistant | Answers any everyday question in plain spoken language |
| 0002 | Calendar Keeper | Creates calendar events from a single spoken sentence |
| 0003 | Meeting Rescheduler | Moves a meeting and tells everyone affected |
| 0004 | Clash Detector | Warns when two events overlap on your calendar |
| 0005 | Slot Finder | Finds a free slot that suits all attendees |
| 0006 | Time Reminder | Reminds you at an exact time |
| 0007 | Location Reminder | Reminds you when you arrive at or leave a place |
| 0008 | Recurring Reminder | Repeats reminders daily, weekly or monthly |
| 0009 | Snooze Handler | Snoozes a reminder by voice |
| 0010 | Alarm Clock | Sets, lists and cancels alarms |
| 0011 | Gentle Waker | Wakes you gradually with rising music |
| 0012 | Multi Timer | Runs several named timers at once |
| 0013 | Stopwatch | Runs a stopwatch with lap times |
| 0014 | To-Do Keeper | Keeps a to-do list you edit by voice |
| 0015 | Priority Sorter | Sorts tasks by priority and due date |
| 0016 | Task Breaker | Splits a big task into small steps |
| 0017 | Due Today Reader | Reads out what is due today |
| 0018 | Task Roller | Moves unfinished tasks to tomorrow automatically |
| 0019 | Shopping List Keeper | Keeps a shared shopping list |
| 0020 | Restock Noter | Adds items when you say you ran out of them |
| 0021 | Voice Note Taker | Saves quick voice notes as text |
| 0022 | Note Searcher | Tags and searches your notes |
| 0023 | Note Cleaner | Turns rambling notes into a clean summary |
| 0024 | Journal Prompter | Prompts a daily journal entry and stores it privately |
| 0025 | Memory Lane Guide | Shows what you wrote on this day last year |

<a id="goals-routines"></a>
## Goals, Routines & Personal Admin

**Section:** PERSONAL ASSISTANT & ORGANIZER  
**Purpose:** Planning, goals, routines, contacts, deadlines, and personal administration.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0026 | Morning Briefer | Gives a morning briefing with weather, schedule and mail |
| 0027 | Evening Briefer | Recaps your day and previews tomorrow |
| 0028 | Weekly Planner | Plans your week around goals and fixed events |
| 0029 | Goal Coach | Tracks long-term goals and progress |
| 0030 | Habit Coach | Tracks daily habits with streaks |
| 0031 | Pomodoro Timer | Runs pomodoro sessions with breaks |
| 0032 | Distraction Blocker | Blocks distracting apps and sites during focus time |
| 0033 | Routine Runner | Runs a chain of actions with one phrase like "good morning" |
| 0034 | Work Mode Starter | Starts a work routine that opens your work apps |
| 0035 | Bedtime Routine Runner | Starts a bedtime routine that dims and silences everything |
| 0036 | Birthday Keeper | Remembers birthdays and anniversaries |
| 0037 | Gift Advisor | Suggests gifts based on what someone likes |
| 0038 | Contact Saver | Stores contacts and details by voice |
| 0039 | Relationship Memory | Remembers how you know each person |
| 0040 | Fact Memory | Remembers facts you ask it to remember |
| 0041 | Forget Command | Forgets a fact when you tell it to |
| 0042 | Item Location Memory | Recalls where you left an item you mentioned |
| 0043 | Password Reminder | Opens your password manager without reading secrets aloud |
| 0044 | Document Keeper | Reminds you before IDs or licences expire |
| 0045 | Bill Reminder | Reminds you before bills are due |
| 0046 | Free Trial Guard | Reminds you to cancel free trials before you are charged |
| 0047 | Deadline Guard | Counts down to important deadlines |
| 0048 | Party Planner | Plans a party with guest list, tasks and budget |
| 0049 | Invitation Sender | Sends invitations and tracks replies |
| 0050 | Meal Planner | Plans weekly meals from foods you like |

<a id="home-everyday"></a>
## Home Life & Everyday Helpers

**Section:** PERSONAL ASSISTANT & ORGANIZER  
**Purpose:** Food, household tasks, travel preparation, reference, and everyday calculations.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0051 | Grocery List Builder | Builds a grocery list from the meal plan |
| 0052 | Cooking Step Reader | Reads recipe steps aloud one at a time |
| 0053 | Recipe Scaler | Scales a recipe for more or fewer people |
| 0054 | Fridge Chef | Suggests a dish from ingredients you have |
| 0055 | Kitchen Helper | Converts cooking units and temperatures |
| 0056 | Laundry Helper | Explains care labels and stain removal |
| 0057 | Cleaning Planner | Rotates household chores among family members |
| 0058 | Packing Helper | Builds a packing list for a trip and its weather |
| 0059 | Move Planner | Plans a house move step by step |
| 0060 | Wardrobe Advisor | Suggests outfits for weather and occasion |
| 0061 | Pros and Cons Weigher | Weighs pros and cons with you |
| 0062 | Random Picker | Flips a coin or picks randomly when you cannot decide |
| 0063 | Daily Quote Giver | Shares a motivating quote each morning |
| 0064 | Energy Planner | Schedules hard tasks for your most energetic hours |
| 0065 | Etiquette Advisor | Advises on polite replies and customs |
| 0066 | Name Pronouncer | Says names and words correctly |
| 0067 | Spelling Helper | Spells any word letter by letter |
| 0068 | Dictionary | Defines words and gives examples |
| 0069 | Thesaurus | Gives synonyms and antonyms |
| 0070 | Unit Converter | Converts lengths, weights and volumes |
| 0071 | Currency Converter | Converts money at current rates |
| 0072 | World Clock | Tells the time anywhere in the world |
| 0073 | Time Zone Meeting Planner | Finds a meeting time across time zones |
| 0074 | Calculator | Does arithmetic and percentages by voice |
| 0075 | Date Calculator | Counts days between dates |

<a id="family-wellbeing"></a>
## Family, Wellbeing & Home Care

**Section:** PERSONAL ASSISTANT & ORGANIZER  
**Purpose:** Family coordination, health reminders, pets, maintenance, errands, and privacy.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0076 | Age Calculator | Tells exact age from a birth date |
| 0077 | Tip Calculator | Splits a bill and calculates tips |
| 0078 | Holiday Checker | Lists public holidays for your region |
| 0079 | Anniversary Planner | Plans surprises for anniversaries |
| 0080 | Calendar Importer | Adds events from emails and tickets to your calendar |
| 0081 | Pickup Reminder | Reminds you to collect kids, parcels or laundry |
| 0082 | Medicine Reminder | Reminds you to take medicines on time |
| 0083 | Water Reminder | Reminds you to drink water |
| 0084 | Posture Reminder | Reminds you to stretch and sit straight |
| 0085 | Eye Care Reminder | Reminds you to rest your eyes every 20 minutes |
| 0086 | Sleep Coach | Suggests a bedtime from your wake-up time |
| 0087 | Plant Carer | Reminds you to water plants |
| 0088 | Pet Carer | Reminds you about pet food, walks and vet visits |
| 0089 | Car Care Reminder | Reminds you about servicing and insurance renewals |
| 0090 | Home Maintenance Reminder | Reminds you about filters, pest control and repairs |
| 0091 | Manual Finder | Finds the user manual for any device you own |
| 0092 | Document Vault | Keeps scans of IDs and certificates encrypted |
| 0093 | Errand Batcher | Groups errands into one efficient trip |
| 0094 | Daily Tip Giver | Teaches one useful tip each day |
| 0095 | Word of the Day | Teaches one new English word each day |
| 0096 | Family Calendar Keeper | Keeps a shared family calendar |
| 0097 | Chore Reward Tracker | Gives kids points for finished chores |
| 0098 | Guest Helper | Shares the Wi-Fi password with guests safely |
| 0099 | Voice Profile Manager | Gives each family member a personal profile |
| 0100 | Privacy Switch | Stops listening completely on command |

<a id="email-meetings"></a>
## Email, Messaging & Meetings

**Section:** COMMUNICATION & SOCIAL  
**Purpose:** Email, texts, chat apps, calls, voicemail, and meeting workflows.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0101 | Email Reader | Reads new emails aloud |
| 0102 | Email Sorter | Sorts mail into important, later and spam |
| 0103 | Email Summarizer | Summarizes long email threads |
| 0104 | Email Writer | Drafts replies in your style |
| 0105 | Email Sender | Sends email only after you confirm aloud |
| 0106 | Email Scheduler | Schedules emails to send later |
| 0107 | Email Cleaner | Unsubscribes from newsletters you never read |
| 0108 | Email Searcher | Finds an old email by description |
| 0109 | Attachment Handler | Saves attachments to the right folder |
| 0110 | Follow-up Tracker | Reminds you when someone has not replied |
| 0111 | SMS Sender | Sends text messages by voice |
| 0112 | SMS Reader | Reads incoming text messages aloud |
| 0113 | WhatsApp Messenger | Sends WhatsApp messages through WhatsApp Web |
| 0114 | WhatsApp Reader | Reads and summarizes WhatsApp chats |
| 0115 | Telegram Messenger | Sends and reads Telegram messages |
| 0116 | Group Chat Summarizer | Summarizes busy group chats |
| 0117 | Caller | Places phone calls by contact name |
| 0118 | Call Answerer | Answers calls and asks callers what they need |
| 0119 | Spam Call Screener | Screens and blocks spam callers |
| 0120 | Voicemail Transcriber | Turns voicemail into text |
| 0121 | Video Call Starter | Starts Meet, Zoom or Teams calls by voice |
| 0122 | Meeting Joiner | Joins scheduled meetings on time |
| 0123 | Meeting Note Taker | Takes notes during meetings |
| 0124 | Meeting Summarizer | Writes meeting summaries with action items |
| 0125 | Meeting Translator | Shows live translated captions in calls |

<a id="notifications-publishing"></a>
## Notifications, Publishing & Speech

**Section:** COMMUNICATION & SOCIAL  
**Purpose:** Notifications, social publishing, message writing, translation, and speaking practice.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0126 | Notification Reader | Reads phone and PC notifications aloud |
| 0127 | Notification Filter | Lets only important notifications through |
| 0128 | Do Not Disturb Manager | Silences notifications during focus or sleep |
| 0129 | Auto Responder | Sends "busy, will call back" replies |
| 0130 | Out-of-Office Manager | Sets vacation replies |
| 0131 | Social Media Poster | Drafts and posts updates to your accounts |
| 0132 | Social Media Scheduler | Schedules posts for the best time |
| 0133 | Comment Summarizer | Summarizes comments on your posts |
| 0134 | Mention Watcher | Tells you when your account is mentioned |
| 0135 | Caption Writer | Writes captions and hashtags |
| 0136 | Bio Writer | Writes profile bios for any platform |
| 0137 | Message Polisher | Makes a message sound polite or professional |
| 0138 | Tone Checker | Warns if a message sounds rude |
| 0139 | Apology Writer | Helps write a sincere apology |
| 0140 | Invitation Writer | Writes invitations for events |
| 0141 | Greeting Writer | Writes birthday and festival wishes |
| 0142 | Thank You Writer | Writes thank-you notes |
| 0143 | Complaint Writer | Writes complaints to companies |
| 0144 | Letter Writer | Writes formal letters |
| 0145 | Translator | Translates text between many languages |
| 0146 | Live Interpreter | Interprets a face-to-face conversation |
| 0147 | Sign Language Helper | Teaches basic sign language |
| 0148 | Accent Coach | Helps you practise pronunciation |
| 0149 | Speech Coach | Gives feedback on a speech you rehearse |
| 0150 | Presentation Coach | Times and rates your presentation practice |

<a id="relationships-community"></a>
## Relationships, Contacts & Community

**Section:** COMMUNICATION & SOCIAL  
**Purpose:** Relationships, contact tools, events, calls, and communication safety.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0151 | Interview Partner | Holds mock job interviews |
| 0152 | Debate Partner | Argues the other side so you can practise |
| 0153 | Conversation Starter | Suggests topics for social situations |
| 0154 | Relationship Advisor | Gives gentle advice on communication |
| 0155 | Conflict Mediator | Helps phrase a calm reply in an argument |
| 0156 | Contact Updater | Keeps contact details current |
| 0157 | Business Card Reader | Saves contacts from a card photo |
| 0158 | Networking Helper | Reminds you to keep in touch with people |
| 0159 | Newsletter Writer | Writes a family or team newsletter |
| 0160 | Announcement Maker | Plays announcements on all home speakers |
| 0161 | Intercom | Lets you talk between rooms through devices |
| 0162 | Broadcast Messenger | Sends one message to a group |
| 0163 | Emergency Contact Caller | Calls your emergency contact on command |
| 0164 | Location Sharer | Shares your live location with chosen people |
| 0165 | Arrival Notifier | Tells family when you reach home |
| 0166 | Read Receipt Watcher | Tells you when an important message is read |
| 0167 | Chat Backup Keeper | Backs up your chat history |
| 0168 | Contact Birthday Messenger | Drafts wishes on contacts' birthdays |
| 0169 | Language Detector | Detects which language a message is in |
| 0170 | Slang Explainer | Explains slang and abbreviations |
| 0171 | Emoji Explainer | Explains what emojis mean |
| 0172 | Voice Message Sender | Records and sends voice notes |
| 0173 | Voice Message Transcriber | Turns received voice notes into text |
| 0174 | Email Signature Maker | Creates professional email signatures |
| 0175 | Phishing Mail Detector | Warns about fake or scam emails |

<a id="communication-companion"></a>
## Communication Automation & Voice Companion

**Section:** COMMUNICATION & SOCIAL  
**Purpose:** Mail rules, call utilities, community writing, companionship, and assistant voice modes.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0176 | Mail Rule Maker | Creates rules to auto-file mail |
| 0177 | Inbox Zero Coach | Helps you clear your inbox daily |
| 0178 | Contact Merger | Merges duplicate contacts |
| 0179 | Call Logger | Logs who called and why |
| 0180 | Call Recorder | Records calls where legal and with consent |
| 0181 | Customer Care Helper | Navigates phone menus for you |
| 0182 | Forum Poster | Drafts questions for forums like Stack Overflow |
| 0183 | Review Writer | Writes product or place reviews |
| 0184 | Feedback Collector | Collects feedback from a group by message |
| 0185 | Poll Maker | Creates quick polls in group chats |
| 0186 | Event Reminder Sender | Reminds guests about an event |
| 0187 | RSVP Tracker | Tracks who is coming to an event |
| 0188 | Pen Pal Partner | Chats in a language you are learning |
| 0189 | Storyteller | Tells stories to children |
| 0190 | Bedtime Reader | Reads books aloud at bedtime |
| 0191 | Joke Teller | Tells jokes on request |
| 0192 | Small Talk Partner | Chats casually when you are bored |
| 0193 | Compliment Giver | Gives encouraging feedback |
| 0194 | Motivator | Gives a pep talk before a big task |
| 0195 | Listener | Listens without judgement when you vent |
| 0196 | Gratitude Prompter | Asks what you are grateful for today |
| 0197 | Personality Mode | Switches between formal, friendly and witty styles |
| 0198 | Wake Word Manager | Changes the wake word to a custom name |
| 0199 | Voice Changer | Changes the assistant's voice, speed and pitch |
| 0200 | Meeting Agenda Writer | Writes agendas before meetings |

<a id="web-research"></a>
## Web Research, News & Public Information

**Section:** RESEARCH, SEARCH & KNOWLEDGE  
**Purpose:** Search, fact checking, news, encyclopedic references, laws, and public programs.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0201 | Web Searcher | Searches the web and reads the best answer |
| 0202 | Deep Researcher | Researches a topic from many sources and reports |
| 0203 | Source Citer | Gives links for every fact it states |
| 0204 | Fact Checker | Checks whether a claim is true |
| 0205 | Rumor Buster | Checks viral forwards against trusted sources |
| 0206 | News Briefer | Reads top headlines |
| 0207 | Topic News Tracker | Follows news on topics you choose |
| 0208 | Local News Reader | Reads news for your city |
| 0209 | News Explainer | Explains the background of a news story |
| 0210 | Bias Checker | Compares how outlets report one story |
| 0211 | Wikipedia Summarizer | Gives a short summary of any topic |
| 0212 | Encyclopedia | Answers history, science and geography questions |
| 0213 | Article Summarizer | Summarizes web articles |
| 0214 | PDF Summarizer | Summarizes PDF files |
| 0215 | Book Summarizer | Summarizes books chapter by chapter |
| 0216 | Video Summarizer | Summarizes YouTube videos from transcripts |
| 0217 | Podcast Summarizer | Summarizes podcast episodes |
| 0218 | Paper Reader | Explains scientific papers simply |
| 0219 | Paper Finder | Finds research papers on a topic |
| 0220 | Citation Formatter | Formats citations in APA, MLA or IEEE |
| 0221 | Literature Reviewer | Compares findings across papers |
| 0222 | Patent Searcher | Searches public patent databases |
| 0223 | Legal Info Finder | Finds and explains public laws in simple words |
| 0224 | Government Scheme Finder | Finds government schemes you may qualify for |
| 0225 | Form Explainer | Explains what each field in a form means |

<a id="discovery-search"></a>
## Product, Place & Visual Discovery

**Section:** RESEARCH, SEARCH & KNOWLEDGE  
**Purpose:** Product research, local places, entertainment lookup, and image-based identification.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0226 | Product Researcher | Compares products by specs and reviews |
| 0227 | Price Comparer | Finds the lowest price across shops |
| 0228 | Review Analyzer | Summarizes pros and cons from many reviews |
| 0229 | Fake Review Spotter | Flags suspicious review patterns |
| 0230 | Job Searcher | Finds job openings matching your skills |
| 0231 | Course Finder | Finds free courses on any skill |
| 0232 | Scholarship Finder | Finds scholarships you can apply for |
| 0233 | College Researcher | Compares colleges and courses |
| 0234 | Exam Info Finder | Finds exam dates, syllabus and results |
| 0235 | Recipe Searcher | Finds recipes by ingredient or diet |
| 0236 | Place Finder | Finds restaurants, shops and services |
| 0237 | Opening Hours Checker | Checks if a place is open now |
| 0238 | Event Finder | Finds concerts, meetups and events nearby |
| 0239 | Movie Info Finder | Gives cast, ratings and showtimes |
| 0240 | Song Identifier | Identifies a song playing nearby |
| 0241 | Lyrics Finder | Finds song lyrics |
| 0242 | Image Searcher | Finds images by description |
| 0243 | Reverse Image Searcher | Finds where an image came from |
| 0244 | Font Identifier | Identifies a font from an image |
| 0245 | Plant Identifier | Identifies plants from a photo |
| 0246 | Bird Identifier | Identifies birds by photo or song |
| 0247 | Insect Identifier | Identifies insects from a photo |
| 0248 | Rock and Mineral Identifier | Identifies stones from a photo |
| 0249 | Landmark Identifier | Identifies landmarks in photos |
| 0250 | Dog Breed Identifier | Identifies dog breeds from photos |

<a id="document-science"></a>
## Documents, Data & Science

**Section:** RESEARCH, SEARCH & KNOWLEDGE  
**Purpose:** Label and document reading, datasets, statistics, mathematics, and science explanations.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0251 | Car Model Identifier | Identifies car models from photos |
| 0252 | Medicine Identifier | Explains a medicine from its label |
| 0253 | Ingredient Checker | Explains food label ingredients |
| 0254 | Allergen Checker | Flags allergens in a product |
| 0255 | Barcode Scanner | Looks up products by barcode |
| 0256 | QR Code Reader | Reads QR codes safely and checks the link |
| 0257 | Translator of Signs | Translates signs and menus from a photo |
| 0258 | Handwriting Reader | Reads handwritten notes from photos |
| 0259 | Document Scanner | Turns photos of pages into clean PDFs |
| 0260 | Table Extractor | Pulls tables out of PDFs into spreadsheets |
| 0261 | Data Finder | Finds public datasets on a topic |
| 0262 | Statistics Explainer | Explains statistics and charts simply |
| 0263 | Chart Reader | Describes what a chart shows |
| 0264 | Math Solver | Solves maths problems step by step |
| 0265 | Equation Grapher | Plots equations and functions |
| 0266 | Physics Solver | Solves physics problems with explanations |
| 0267 | Chemistry Helper | Balances equations and explains reactions |
| 0268 | Biology Explainer | Explains biology topics with diagrams |
| 0269 | Astronomy Guide | Tells what planets and stars are visible tonight |
| 0270 | Moon Phase Teller | Tells the moon phase and sunrise and sunset times |
| 0271 | Weather Expert | Explains weather patterns and forecasts |
| 0272 | Tsunami and Volcano Watcher | Reports official tsunami and volcano alerts |
| 0273 | History Teller | Tells what happened on this day in history |
| 0274 | Geography Quizmaster | Quizzes you on countries and capitals |
| 0275 | Etymology Finder | Explains where words come from |

<a id="knowledge-learning"></a>
## Knowledge, Learning & Reference

**Section:** RESEARCH, SEARCH & KNOWLEDGE  
**Purpose:** Knowledge tools, study support, writing feedback, personal search, and saved reading.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0276 | Quote Finder | Finds who said a quote |
| 0277 | Trivia Master | Answers and asks trivia questions |
| 0278 | Concept Explainer | Explains any concept like you are ten |
| 0279 | Analogy Maker | Explains hard ideas with analogies |
| 0280 | Mind Map Maker | Builds a mind map of a topic |
| 0281 | Timeline Maker | Builds a timeline of events |
| 0282 | Comparison Table Maker | Builds side-by-side comparison tables |
| 0283 | Glossary Maker | Builds a glossary from a document |
| 0284 | Study Guide Maker | Turns notes into a study guide |
| 0285 | Flashcard Maker | Creates flashcards from any text |
| 0286 | Quiz Maker | Creates practice quizzes |
| 0287 | Tutor | Teaches a subject step by step at your pace |
| 0288 | Homework Helper | Guides you to solve homework yourself |
| 0289 | Essay Feedback Giver | Reviews essays for structure and clarity |
| 0290 | Plagiarism Checker | Checks text for copied passages |
| 0291 | Reading Level Checker | Rates how easy a text is to read |
| 0292 | Grammar Checker | Corrects grammar mistakes in your writing |
| 0293 | Knowledge Base Builder | Builds a searchable library of your files |
| 0294 | Personal Search Engine | Searches across all your notes, mail and files |
| 0295 | Bookmark Organizer | Sorts and tags saved links |
| 0296 | Read Later Keeper | Saves articles and reads them to you later |
| 0297 | Archive Finder | Finds old versions of web pages |
| 0298 | Open Source Finder | Finds open-source projects that solve a need |
| 0299 | Alternative Finder | Finds free alternatives to paid software |
| 0300 | Price History Checker | Shows whether a deal is really cheaper than usual |

<a id="desktop-files"></a>
## Apps, Windows & File Automation

**Section:** COMPUTER & SYSTEM CONTROL  
**Purpose:** Launchers, windows, folders, file organization, archives, documents, and backups.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0301 | App Launcher | Opens any installed app by name |
| 0302 | App Closer | Closes an app by voice |
| 0303 | Window Switcher | Switches to a named window |
| 0304 | Window Arranger | Snaps windows side by side |
| 0305 | Window Minimizer | Minimizes or maximizes windows |
| 0306 | Desktop Revealer | Shows the desktop instantly |
| 0307 | Virtual Desktop Manager | Creates and switches virtual desktops |
| 0308 | Full Screen Toggler | Puts the assistant or an app in full screen |
| 0309 | Mini Mode Toggler | Shrinks the assistant to a floating orb |
| 0310 | Always-on-Top Toggler | Keeps a window above others |
| 0311 | Folder Opener | Opens Downloads, Documents or any folder |
| 0312 | File Finder | Finds files by name, type or date |
| 0313 | File Opener | Opens a found file in the right app |
| 0314 | File Mover | Moves files to a folder by voice |
| 0315 | File Renamer | Renames files in bulk with a pattern |
| 0316 | File Organizer | Sorts Downloads into folders by type |
| 0317 | Duplicate Finder | Finds and removes duplicate files |
| 0318 | Large File Finder | Finds files taking up the most space |
| 0319 | Disk Cleaner | Clears temporary files and caches |
| 0320 | Recycle Bin Manager | Empties or restores the recycle bin |
| 0321 | Zip Maker | Compresses and extracts archives |
| 0322 | File Converter | Converts files between formats |
| 0323 | PDF Tool | Merges, splits and compresses PDFs |
| 0324 | Image Resizer | Resizes and compresses images in bulk |
| 0325 | Backup Maker | Backs up chosen folders on a schedule |

<a id="screen-devices"></a>
## Screen, Input & Device Controls

**Section:** COMPUTER & SYSTEM CONTROL  
**Purpose:** Screen capture, accessibility, typing, peripherals, audio, and connectivity controls.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0326 | Restore Helper | Restores files from backups |
| 0327 | Cloud Syncer | Syncs folders with free cloud storage |
| 0328 | Screenshot Taker | Takes full or window screenshots |
| 0329 | Screen Recorder | Records the screen with audio |
| 0330 | Screen Reader | Reads text on the screen aloud |
| 0331 | Screen Explainer | Explains what is on the screen |
| 0332 | Clipboard Manager | Keeps a history of copied items |
| 0333 | Clipboard Reader | Reads the clipboard aloud |
| 0334 | Dictation Typist | Types what you say into any app |
| 0335 | Text Expander | Expands short codes into full text |
| 0336 | Keyboard Shortcut Runner | Presses key combos by voice |
| 0337 | Mouse Controller | Moves and clicks the mouse by voice |
| 0338 | Form Filler | Fills forms with your saved details |
| 0339 | Macro Recorder | Records and replays repetitive actions |
| 0340 | Volume Controller | Sets, raises, lowers and mutes volume |
| 0341 | Audio Device Switcher | Switches between speakers and headphones |
| 0342 | Microphone Muter | Mutes the microphone system-wide |
| 0343 | Brightness Controller | Changes screen brightness |
| 0344 | Night Light Toggler | Turns the blue-light filter on or off |
| 0345 | Dark Mode Toggler | Switches between dark and light themes |
| 0346 | Wallpaper Changer | Changes the wallpaper by voice |
| 0347 | Wi-Fi Controller | Turns Wi-Fi on or off and joins networks |
| 0348 | Bluetooth Controller | Pairs and connects Bluetooth devices |
| 0349 | Hotspot Controller | Turns the mobile hotspot on or off |
| 0350 | Airplane Mode Toggler | Toggles airplane mode |

<a id="pc-health"></a>
## Network, PC Health & Maintenance

**Section:** COMPUTER & SYSTEM CONTROL  
**Purpose:** Network tools, hardware telemetry, performance, updates, and device maintenance.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0351 | Network Checker | Tests internet speed and connection |
| 0352 | Network Fixer | Resets the network adapter when internet fails |
| 0353 | IP Teller | Tells your local and public IP address |
| 0354 | Battery Reporter | Reports battery level and time left |
| 0355 | Power Plan Switcher | Switches between saver and performance modes |
| 0356 | Charging Guard | Warns when the battery is full or low |
| 0357 | CPU Monitor | Reports processor usage |
| 0358 | RAM Monitor | Reports memory usage |
| 0359 | Disk Monitor | Reports free disk space |
| 0360 | Temperature Monitor | Warns when the PC overheats |
| 0361 | Process Killer | Ends frozen programs |
| 0362 | Startup Manager | Disables slow startup apps |
| 0363 | Service Manager | Starts or stops background services |
| 0364 | Driver Checker | Checks for outdated drivers |
| 0365 | Update Manager | Installs Windows and app updates |
| 0366 | Software Installer | Installs apps with winget by voice |
| 0367 | Software Uninstaller | Removes unwanted apps |
| 0368 | Printer Helper | Prints documents and checks printer status |
| 0369 | Scanner Helper | Scans paper documents |
| 0370 | Display Manager | Changes resolution and arranges monitors |
| 0371 | Projector Helper | Switches display to a projector |
| 0372 | Lock Screen | Locks the PC by voice |
| 0373 | Sleep Mode | Puts the PC to sleep |
| 0374 | Hibernate Mode | Hibernates the PC |
| 0375 | Log Off | Signs out of Windows |

<a id="power-browser"></a>
## Power, Diagnostics & Connected Devices

**Section:** COMPUTER & SYSTEM CONTROL  
**Purpose:** Power actions, diagnostics, display/browser controls, phone links, and multi-PC tools.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0376 | Shutdown Scheduler | Shuts down at a set time |
| 0377 | Shutdown Canceller | Cancels a scheduled shutdown |
| 0378 | Restart Helper | Restarts the PC after confirmation |
| 0379 | Boot Timer | Reports how long startup takes |
| 0380 | Uptime Reporter | Tells how long the PC has been on |
| 0381 | System Info Reporter | Tells your PC model, OS and specs |
| 0382 | Health Checker | Runs a full PC health check |
| 0383 | Error Explainer | Explains Windows error messages |
| 0384 | Crash Reporter | Summarizes why an app crashed |
| 0385 | Event Log Reader | Summarizes important system events |
| 0386 | Font Installer | Installs fonts |
| 0387 | Language Switcher | Changes keyboard or system language |
| 0388 | Accessibility Helper | Turns on magnifier, captions or high contrast |
| 0389 | Typing Tutor | Teaches touch typing |
| 0390 | Game Mode Toggler | Optimizes the PC for gaming |
| 0391 | Taskbar Customizer | Pins or unpins apps on the taskbar |
| 0392 | Calendar Widget | Shows a small calendar on demand |
| 0393 | Sticky Note Maker | Creates desktop sticky notes |
| 0394 | Tab Manager | Lists, closes and restores browser tabs |
| 0395 | Browser Controller | Opens sites, goes back, refreshes and scrolls |
| 0396 | Download Manager | Monitors and organizes downloads |
| 0397 | Phone Mirror | Shows your phone screen on the PC |
| 0398 | Phone File Transfer | Moves files between phone and PC |
| 0399 | Remote Desktop Helper | Connects to your other PCs |
| 0400 | Multi-PC Controller | Sends commands to your other computers |

<a id="coding-workflow"></a>
## Coding, Debugging & Team Workflow

**Section:** DEVELOPER & ENGINEER  
**Purpose:** Code authoring, review, debugging, tests, Git, issues, and release workflow.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0401 | Code Writer | Writes code in any language from a description |
| 0402 | Code Explainer | Explains what a piece of code does |
| 0403 | Code Reviewer | Reviews code for bugs and style |
| 0404 | Bug Finder | Finds the cause of a bug |
| 0405 | Bug Fixer | Proposes and applies a fix |
| 0406 | Error Translator | Explains compiler and runtime errors |
| 0407 | Stack Trace Reader | Points to the line that failed |
| 0408 | Refactor Helper | Cleans up messy code safely |
| 0409 | Code Commenter | Adds clear comments and docstrings |
| 0410 | Code Translator | Converts code between languages |
| 0411 | Test Writer | Writes unit tests for your code |
| 0412 | Test Runner | Runs tests and reports failures |
| 0413 | Build Runner | Runs builds and explains errors |
| 0414 | Linter | Checks code style automatically |
| 0415 | Formatter | Formats code consistently |
| 0416 | Dependency Manager | Installs and updates packages |
| 0417 | Vulnerable Package Checker | Finds packages with known security issues |
| 0418 | License Checker | Checks open-source licences of dependencies |
| 0419 | Git Assistant | Commits, pushes and pulls by voice |
| 0420 | Commit Message Writer | Writes clear commit messages |
| 0421 | Branch Manager | Creates and switches branches |
| 0422 | Merge Conflict Helper | Helps resolve merge conflicts |
| 0423 | Pull Request Writer | Writes pull request descriptions |
| 0424 | Pull Request Reviewer | Reviews pull requests |
| 0425 | Issue Tracker | Creates and updates GitHub issues |

<a id="api-data"></a>
## Documentation, APIs & Data Work

**Section:** DEVELOPER & ENGINEER  
**Purpose:** Project documents, APIs, databases, SQL, scripting, data cleanup, and analysis.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0426 | Changelog Writer | Writes release notes from commits |
| 0427 | README Writer | Writes project documentation |
| 0428 | API Documenter | Documents APIs from code |
| 0429 | API Tester | Sends test requests to APIs |
| 0430 | API Designer | Designs clean REST or GraphQL APIs |
| 0431 | Database Designer | Designs database tables |
| 0432 | SQL Writer | Writes SQL queries from plain English |
| 0433 | SQL Explainer | Explains what a query does |
| 0434 | Query Optimizer | Speeds up slow database queries |
| 0435 | Data Migrator | Plans safe database migrations |
| 0436 | Regex Writer | Writes and explains regular expressions |
| 0437 | Automation Script Writer | Writes automation scripts |
| 0438 | Shell Command Helper | Explains and builds terminal commands |
| 0439 | Project Scaffolder | Creates new project templates |
| 0440 | Web Developer | Builds websites and web apps |
| 0441 | Frontend Designer | Builds user interfaces from a description |
| 0442 | Mobile App Builder | Builds Android and iOS apps |
| 0443 | Desktop App Builder | Builds desktop applications |
| 0444 | Game Developer | Helps build simple games |
| 0445 | Chatbot Builder | Builds chatbots for websites |
| 0446 | Browser Extension Builder | Builds browser extensions |
| 0447 | Automation Engineer | Automates repetitive computer tasks |
| 0448 | Web Scraper | Collects public data from websites responsibly |
| 0449 | Data Cleaner | Cleans messy spreadsheets and CSV files |
| 0450 | Data Analyst | Analyzes data and finds trends |

<a id="ai-infrastructure"></a>
## Data, AI, Cloud & Performance

**Section:** DEVELOPER & ENGINEER  
**Purpose:** Charts, machine learning, AI agents, local models, deployment, monitoring, and profiling.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0451 | Chart Maker | Turns data into charts |
| 0452 | Dashboard Builder | Builds live data dashboards |
| 0453 | Machine Learning Trainer | Trains simple ML models on your data |
| 0454 | Model Evaluator | Measures how accurate a model is |
| 0455 | Prompt Engineer | Writes better prompts for AI models |
| 0456 | AI Agent Builder | Builds AI agents with tools |
| 0457 | Local AI Runner | Runs AI models offline on your PC |
| 0458 | Server Setup Helper | Sets up web servers |
| 0459 | Docker Helper | Writes and runs Docker containers |
| 0460 | Cloud Deployer | Deploys apps to free hosting |
| 0461 | CI Pipeline Builder | Sets up automatic testing on GitHub |
| 0462 | Log Analyzer | Finds problems in log files |
| 0463 | Uptime Monitor | Watches your websites and alerts when down |
| 0464 | Performance Profiler | Finds slow parts of a program |
| 0465 | Memory Leak Finder | Finds memory leaks |
| 0466 | Load Tester | Tests how much traffic an app can handle |
| 0467 | Accessibility Auditor | Checks apps for accessibility problems |
| 0468 | SEO Auditor | Checks websites for search ranking issues |
| 0469 | Website Speed Tester | Measures page load speed |
| 0470 | Broken Link Checker | Finds broken links on a site |
| 0471 | Config Explainer | Explains configuration files |
| 0472 | Environment Setup Helper | Installs the tools a project needs |
| 0473 | Version Upgrader | Upgrades frameworks to newer versions |
| 0474 | Code Search | Finds where something is used across a project |
| 0475 | Architecture Diagrammer | Draws diagrams of how a system works |

<a id="engineering-builder"></a>
## Architecture, Engineering & Assistant Building

**Section:** DEVELOPER & ENGINEER  
**Purpose:** System design, engineering tools, learning, project scaffolding, and assistant extensions.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0476 | Flowchart Maker | Turns logic into flowcharts |
| 0477 | Pseudocode Writer | Writes step-by-step plans before coding |
| 0478 | Algorithm Teacher | Teaches algorithms and data structures |
| 0479 | Interview Coder | Practises coding interview problems |
| 0480 | Competitive Coding Coach | Explains contest problems |
| 0481 | Snippet Keeper | Saves reusable code snippets |
| 0482 | Code Complexity Checker | Flags functions that are too complex |
| 0483 | Pair Programmer | Codes alongside you and talks through ideas |
| 0484 | Electronics Helper | Explains circuits and components |
| 0485 | Arduino Programmer | Writes code for Arduino and microcontrollers |
| 0486 | Raspberry Pi Helper | Sets up Raspberry Pi projects |
| 0487 | 3D Printing Helper | Prepares and checks 3D print files |
| 0488 | CAD Helper | Helps model simple 3D parts |
| 0489 | Engineering Calculator | Does engineering unit and formula calculations |
| 0490 | Simulation Runner | Runs simple physics or circuit simulations |
| 0491 | Spreadsheet Formula Writer | Writes Excel and Sheets formulas |
| 0492 | Macro Writer | Writes Excel and Office macros |
| 0493 | Low-Code Builder | Builds simple apps without coding |
| 0494 | Plugin Installer | Adds new skills or plugins to the assistant |
| 0495 | Self Updater | Updates the assistant's own code safely |
| 0496 | Self Diagnoser | Finds and reports its own errors |
| 0497 | Feature Builder | Builds a new assistant feature you describe |
| 0498 | Code Backup Keeper | Backs up your projects to GitHub |
| 0499 | Database Backup Scheduler | Backs up your databases automatically |
| 0500 | Localization Helper | Translates your app's text into other languages |

<a id="device-account-audit"></a>
## Personal Network, Device & Account Audits

**Section:** CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY)  
**Purpose:** Authorized audits of owned devices, networks, accounts, credentials, and permissions.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0501 | Ethical Hacker | Tests your own PC for weak spots with your permission |
| 0502 | Network Scanner | Lists every device on your home network |
| 0503 | Unknown Device Alerter | Warns when a new device joins your Wi-Fi |
| 0504 | Router Auditor | Checks your router for default passwords and old firmware |
| 0505 | Open Port Checker | Finds open ports on your own PC |
| 0506 | Firewall Manager | Checks and adjusts Windows Firewall rules |
| 0507 | Antivirus Runner | Runs Windows Defender scans by voice |
| 0508 | Malware Explainer | Explains what a detected threat does |
| 0509 | Quarantine Manager | Reviews and removes quarantined files |
| 0510 | Suspicious Process Spotter | Flags unknown programs using lots of resources |
| 0511 | Startup Threat Checker | Checks startup entries for suspicious programs |
| 0512 | Browser Extension Auditor | Flags risky browser extensions |
| 0513 | Password Strength Checker | Rates how strong a password is |
| 0514 | Password Generator | Creates strong random passwords |
| 0515 | Breach Checker | Checks if your email appeared in known data breaches |
| 0516 | Reused Password Finder | Finds passwords you used on many sites |
| 0517 | Two-Factor Coach | Helps turn on two-factor login everywhere |
| 0518 | Recovery Code Keeper | Reminds you to store recovery codes safely |
| 0519 | Account Auditor | Lists online accounts you forgot about |
| 0520 | Privacy Settings Auditor | Reviews privacy settings on your accounts |
| 0521 | App Permission Auditor | Lists apps using camera, mic or location |
| 0522 | Webcam Guard | Alerts when any app turns on the webcam |
| 0523 | Microphone Guard | Alerts when any app uses the microphone |
| 0524 | Phishing Link Checker | Checks links before you open them |
| 0525 | Scam Message Detector | Spots scam SMS and WhatsApp messages |

<a id="malware-web-defense"></a>
## Malware, Web Defense & Security Learning

**Section:** CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY)  
**Purpose:** Threat response, web defenses, patch guidance, secure labs, and defensive education.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0526 | Fake Website Detector | Warns about lookalike shopping or bank sites |
| 0527 | Download Scanner | Scans downloaded files before opening |
| 0528 | Email Header Analyzer | Shows where an email really came from |
| 0529 | Attachment Sandbox | Opens risky attachments safely in isolation |
| 0530 | Encryption Helper | Encrypts private files and folders |
| 0531 | Secure Deleter | Deletes sensitive files permanently |
| 0532 | Disk Encryption Checker | Checks if BitLocker is on |
| 0533 | Backup Integrity Checker | Verifies backups can be restored |
| 0534 | Ransomware Guard | Protects key folders from unauthorized changes |
| 0535 | VPN Manager | Connects to your VPN by voice |
| 0536 | DNS Protector | Switches to a safe, privacy-friendly DNS |
| 0537 | Public Wi-Fi Guard | Warns when you join an unsafe network |
| 0538 | Security Update Checker | Ensures security patches are installed |
| 0539 | Login Alert Watcher | Alerts you about new logins to your accounts |
| 0540 | Failed Login Watcher | Reports failed sign-in attempts on your PC |
| 0541 | Security Log Reader | Summarizes Windows security events |
| 0542 | Website Security Checker | Checks your own site for common weaknesses |
| 0543 | SSL Certificate Checker | Warns before your site's certificate expires |
| 0544 | Code Security Scanner | Finds security bugs in your code |
| 0545 | Secret Leak Finder | Finds API keys accidentally committed to git |
| 0546 | Dependency Patch Advisor | Suggests safe upgrades for vulnerable packages |
| 0547 | Security Headers Checker | Checks your website's security headers |
| 0548 | CTF Coach | Teaches capture-the-flag security challenges |
| 0549 | Security Tutor | Teaches how attacks work so you can defend |
| 0550 | Lab Builder | Sets up a safe practice lab for security learning |

<a id="privacy-incident"></a>
## Privacy, Integrity & Incident Response

**Section:** CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY)  
**Purpose:** Integrity checks, privacy, identity protection, secure sharing, and incident handling.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0551 | Hash Checker | Verifies downloads match their official checksum |
| 0552 | File Integrity Monitor | Alerts when important files change |
| 0553 | USB Guard | Scans USB drives when plugged in |
| 0554 | Parental Controls Manager | Sets safe browsing for children |
| 0555 | Screen Time Manager | Limits device time for kids |
| 0556 | Safe Search Enforcer | Turns on safe search filters |
| 0557 | Data Exposure Checker | Finds your personal info exposed on public sites |
| 0558 | Digital Footprint Reviewer | Shows what the web knows about you |
| 0559 | Data Removal Helper | Drafts requests to delete your data from sites |
| 0560 | Cookie Cleaner | Clears tracking cookies |
| 0561 | Tracker Blocker | Blocks web trackers and ads |
| 0562 | Privacy Report Maker | Summarizes which sites tracked you this week |
| 0563 | Identity Theft Helper | Guides you step by step if your identity is stolen |
| 0564 | Account Recovery Guide | Helps recover a hacked account |
| 0565 | Incident Responder | Guides you through a suspected hack calmly |
| 0566 | Evidence Preserver | Saves screenshots and logs of a cyber incident |
| 0567 | Cybercrime Reporter | Helps file a report on the national cybercrime portal |
| 0568 | Bank Fraud Responder | Lists steps to block cards after fraud |
| 0569 | SIM Swap Guard | Explains how to protect your number from SIM swap |
| 0570 | Device Wipe Helper | Guides remote wipe of a lost device |
| 0571 | Security Checklist Runner | Runs a monthly security checklist |
| 0572 | Security Score Giver | Gives your overall security score |
| 0573 | Threat News Briefer | Reads news on new scams and threats |
| 0574 | Vulnerability Explainer | Explains new security flaws in simple words |
| 0575 | Smart Home Security Auditor | Checks smart devices for weak settings |

<a id="home-security"></a>
## Home Security, Safety Controls & Privacy

**Section:** CYBERSECURITY & ETHICAL HACKER (YOUR OWN SYSTEMS ONLY)  
**Purpose:** Owned smart-home security, family controls, access safeguards, and privacy protections.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0576 | Camera Feed Protector | Ensures home cameras are not public |
| 0577 | Guest Network Setup Helper | Sets up a separate Wi-Fi for guests |
| 0578 | Password Rotation Reminder | Reminds you to change key passwords |
| 0579 | Secure Notes Keeper | Keeps sensitive notes encrypted |
| 0580 | Secure File Sharer | Shares files with expiring links |
| 0581 | Message Encryptor | Encrypts a message for a trusted contact |
| 0582 | Access Log Keeper | Logs who used the assistant and when |
| 0583 | Voice Lock | Refuses sensitive commands from unknown voices |
| 0584 | PIN Protector | Asks for a PIN before risky actions |
| 0585 | Confirmation Guard | Asks for a spoken yes before dangerous actions |
| 0586 | Command Audit Trail | Keeps a history of every action taken |
| 0587 | Permission Manager | Lets you choose which powers the assistant has |
| 0588 | Kill Switch | Instantly stops all assistant actions |
| 0589 | Sandbox Runner | Runs unknown scripts safely isolated |
| 0590 | Script Explainer | Explains what a script will do before running it |
| 0591 | Macro Virus Checker | Warns about macros in Office files |
| 0592 | Screen Lock Timer | Locks the PC when you walk away |
| 0593 | Proximity Lock | Locks the PC when your phone leaves |
| 0594 | Privacy Screen Mode | Hides sensitive windows during screen sharing |
| 0595 | Clipboard Guard | Clears copied passwords after a short time |
| 0596 | Social Engineering Coach | Teaches you to spot manipulation tricks |
| 0597 | Fake Call Recognizer | Warns about impersonation call scripts |
| 0598 | Deepfake Spotter | Flags signs of AI-faked images or voices |
| 0599 | Security Drill Runner | Runs practice phishing tests for your family |
| 0600 | Wi-Fi Password Changer | Helps you change your Wi-Fi password safely |

<a id="emergency-response"></a>
## Emergency Response & Incident Capture

**Section:** SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL)  
**Purpose:** Emergency contacts, personal safety, first aid, police guidance, and incident notes.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0601 | Emergency Caller | Calls emergency services on command |
| 0602 | SOS Sender | Sends your location to trusted contacts in danger |
| 0603 | Panic Phrase Listener | Triggers silent help when you say a secret phrase |
| 0604 | Fall Detector | Calls for help if a fall is detected by a wearable |
| 0605 | Check-in Guard | Alerts family if you miss a safety check-in |
| 0606 | Walk Home Guard | Watches your trip and alerts if you stop unexpectedly |
| 0607 | Fake Call Maker | Rings your phone to help you leave unsafe situations |
| 0608 | Siren Player | Plays a loud alarm to scare off danger |
| 0609 | Incident Recorder | Records audio or video when you feel unsafe |
| 0610 | First Aid Guide | Talks you through first aid step by step |
| 0611 | CPR Coach | Counts CPR compressions out loud |
| 0612 | Poison Info Helper | Gives poison control steps and numbers |
| 0613 | Burn and Cut Guide | Explains how to treat minor injuries |
| 0614 | Hospital Finder | Finds the nearest open hospital |
| 0615 | Pharmacy Finder | Finds nearby open pharmacies |
| 0616 | Blood Bank Finder | Finds blood banks and donors |
| 0617 | Ambulance Tracker | Shares ambulance contact and route info |
| 0618 | Police Station Finder | Finds the nearest police station |
| 0619 | Complaint Drafter | Drafts a clear police complaint |
| 0620 | FIR Guide | Explains how to file an FIR and your rights |
| 0621 | Lost Item Reporter | Drafts a report for lost documents or phones |
| 0622 | Stolen Phone Helper | Blocks a stolen phone using its IMEI portal |
| 0623 | Vehicle Theft Helper | Lists steps after a vehicle is stolen |
| 0624 | Accident Reporter | Records accident details, photos and witnesses |
| 0625 | Witness Note Taker | Writes down what you saw while it is fresh |

<a id="evidence-legal"></a>
## Evidence, Legal Help & Home Hazards

**Section:** SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL)  
**Purpose:** Evidence management, legal/traffic guidance, and home hazard alerts.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0626 | Evidence Organizer | Organizes photos, receipts and messages for a case |
| 0627 | Timeline Builder | Builds a dated timeline of an incident |
| 0628 | Legal Rights Explainer | Explains your rights in simple words |
| 0629 | Lawyer Finder | Finds free legal aid services |
| 0630 | Consumer Complaint Filer | Helps file consumer court complaints |
| 0631 | Traffic Rules Guide | Explains traffic rules and fines |
| 0632 | Challan Checker | Checks traffic fines on official portals |
| 0633 | Licence Renewal Guide | Guides renewal of driving licence and documents |
| 0634 | Fire Safety Coach | Explains fire escape plans and extinguisher use |
| 0635 | Smoke Alarm Monitor | Alerts you when a smart smoke alarm sounds |
| 0636 | Gas Leak Alert | Alerts when a gas sensor detects a leak |
| 0637 | Water Leak Alert | Alerts when a leak sensor gets wet |
| 0638 | Flood Watcher | Warns about flood alerts in your area |
| 0639 | Storm Watcher | Warns about cyclones and severe weather |
| 0640 | Heat Wave Alerter | Warns about extreme heat and gives tips |
| 0641 | Lightning Alerter | Warns when lightning is detected near you |
| 0642 | Earthquake Safety Coach | Explains what to do during an earthquake |
| 0643 | Disaster Kit Planner | Builds an emergency supply checklist |
| 0644 | Evacuation Planner | Plans escape routes for your home and area |
| 0645 | Power Cut Helper | Tracks outages and conserves battery |
| 0646 | Doorbell Watcher | Shows who is at the door |
| 0647 | Visitor Logger | Logs visitors seen by your own door camera |
| 0648 | Package Theft Guard | Alerts when a delivery is left and picked up |
| 0649 | Home Alarm Controller | Arms and disarms your own security system |
| 0650 | Motion Alert | Alerts when your own camera sees motion while away |

<a id="family-travel-safety"></a>
## Home, Family & Personal Safety

**Section:** SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL)  
**Purpose:** Home safety, child/elder care, health/food safety, route, and travel safeguards.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0651 | Away Mode | Turns lights on and off to look like someone is home |
| 0652 | Window and Door Monitor | Reports which doors or windows are open |
| 0653 | Child Safety Monitor | Alerts if kids open dangerous cabinets or doors |
| 0654 | Baby Monitor | Alerts when the baby cries |
| 0655 | Elder Care Watcher | Checks on elderly family with gentle reminders |
| 0656 | Medication Safety Checker | Warns about dangerous medicine combinations |
| 0657 | Food Safety Checker | Says if food is safe after a given time |
| 0658 | Recall Watcher | Alerts you about recalled products you own |
| 0659 | Scam Hotline Helper | Gives official numbers to report scams |
| 0660 | Fraud Pattern Spotter | Spots unusual transactions in your accounts |
| 0661 | Missing Person Guide | Lists official steps if someone goes missing |
| 0662 | Safety Route Planner | Plans well-lit, busy walking routes |
| 0663 | Ride Safety Checker | Shares cab details with family |
| 0664 | Driver Fatigue Alerter | Reminds you to rest on long drives |
| 0665 | Speed Limit Reminder | Tells the speed limit on your current road |
| 0666 | Drunk Driving Preventer | Suggests a cab when you should not drive |
| 0667 | Road Hazard Alerter | Warns about reported accidents ahead |
| 0668 | Travel Advisory Checker | Checks official travel safety advisories |
| 0669 | Embassy Finder | Finds your embassy abroad |
| 0670 | Lost Passport Helper | Guides you when a passport is lost abroad |
| 0671 | Cyberbullying Helper | Helps record and report online harassment |
| 0672 | Harassment Reporter | Helps report harassment to platforms and police |
| 0673 | Threat Message Saver | Saves threatening messages as evidence |
| 0674 | Safe Contact List | Keeps important emergency numbers ready |
| 0675 | Medical ID Keeper | Stores blood group and allergies for responders |

<a id="public-safety-followup"></a>
## Travel, Fraud & Public Safety Follow-up

**Section:** SAFETY, EMERGENCY & POLICE-STYLE HELPER (LAWFUL)  
**Purpose:** Claims, disaster readiness, workplace safety, harassment, fraud, and public resources.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0676 | Insurance Claim Helper | Guides you through accident or theft claims |
| 0677 | Neighbourhood Alert Reader | Reads local safety alerts |
| 0678 | Weather Emergency Planner | Plans what to do before a storm hits |
| 0679 | Generator Safety Coach | Explains safe generator and inverter use |
| 0680 | Electrical Safety Coach | Warns about overloaded sockets |
| 0681 | Pool Safety Watcher | Alerts if a child goes near a pool alone |
| 0682 | Workplace Safety Coach | Explains safety rules for your work |
| 0683 | Lab Safety Coach | Explains chemical and lab safety |
| 0684 | Self Defence Teacher | Teaches basic self-defence moves |
| 0685 | Calm Down Coach | Guides breathing during panic or shock |
| 0686 | Crisis Line Connector | Connects you to mental health helplines |
| 0687 | Report Writer | Writes a formal report of any incident |
| 0688 | Case Follow-up Tracker | Reminds you to follow up on a complaint |
| 0689 | Court Date Reminder | Reminds you about hearing dates |
| 0690 | Document Verifier | Explains how to verify official documents |
| 0691 | Counterfeit Note Checker | Explains how to spot fake currency |
| 0692 | Fake Product Checker | Explains how to verify genuine products |
| 0693 | Safe Online Shopping Guide | Checks a seller before you buy |
| 0694 | Rental Scam Checker | Spots fake rental listings |
| 0695 | Job Scam Checker | Spots fake job offers |
| 0696 | Loan App Scam Checker | Warns about illegal loan apps |
| 0697 | Charity Verifier | Checks if a charity is registered |
| 0698 | Public Safety Briefer | Gives a daily local safety summary |
| 0699 | Women Safety Helpline Connector | Connects to women's safety helplines |
| 0700 | Child Helpline Connector | Connects to child helplines and explains how to report abuse |

<a id="device-travel-tracking"></a>
## Personal Devices, Travel & Price Alerts

**Section:** TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT)  
**Purpose:** Personal device/location tracking, travel status, delivery, commute, and price tracking.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0701 | Phone Finder | Locates your own lost phone |
| 0702 | Laptop Finder | Locates your own lost laptop |
| 0703 | Earbud Finder | Locates your Bluetooth earbuds |
| 0704 | Key Finder | Finds keys with a Bluetooth tag |
| 0705 | Bag Tracker | Tracks your luggage with a tag |
| 0706 | Vehicle Tracker | Shows where your own car or bike is parked |
| 0707 | Parking Spot Saver | Remembers where you parked |
| 0708 | Family Locator | Shows family locations when they share them |
| 0709 | Kid Location Alerts | Alerts when your child reaches or leaves school |
| 0710 | Pet Tracker | Tracks your pet with a GPS collar |
| 0711 | Parcel Tracker | Tracks deliveries from any courier |
| 0712 | Order Tracker | Tracks online orders from all shops |
| 0713 | Return Tracker | Tracks refunds and return pickups |
| 0714 | Flight Tracker | Tracks flight status and gate changes |
| 0715 | Train Tracker | Tracks live train running status |
| 0716 | Bus Tracker | Shows when the next bus arrives |
| 0717 | Cab Tracker | Tracks your booked cab |
| 0718 | Traffic Tracker | Reports live traffic on your route |
| 0719 | Commute Timer | Tells when to leave to arrive on time |
| 0720 | Fuel Price Tracker | Tracks petrol and diesel prices |
| 0721 | Price Drop Tracker | Alerts when a product gets cheaper |
| 0722 | Stock Tracker | Tracks share prices you follow |
| 0723 | Crypto Tracker | Tracks cryptocurrency prices |
| 0724 | Gold Price Tracker | Tracks gold and silver rates |
| 0725 | Exchange Rate Tracker | Tracks currency rates |

<a id="money-usage-health"></a>
## Money, Usage & Health Metrics

**Section:** TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT)  
**Purpose:** Financial activity, household usage, digital wellbeing, productivity, and health measures.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0726 | Expense Tracker | Tracks spending by category |
| 0727 | Bank Balance Watcher | Reports balances from bank messages |
| 0728 | Salary Tracker | Confirms salary has arrived |
| 0729 | Investment Tracker | Tracks mutual funds and portfolio value |
| 0730 | Loan Tracker | Tracks EMIs and loan balance |
| 0731 | Credit Score Watcher | Reminds you to check your credit score |
| 0732 | Bill Tracker | Tracks utility bills and usage |
| 0733 | Electricity Usage Tracker | Tracks home power consumption |
| 0734 | Water Usage Tracker | Tracks water consumption |
| 0735 | Data Usage Tracker | Tracks mobile and Wi-Fi data use |
| 0736 | Screen Time Tracker | Tracks your own device usage |
| 0737 | Phone Pickup Counter | Counts how often you unlock your phone |
| 0738 | Productivity Tracker | Measures focused work hours |
| 0739 | Time Tracker | Tracks time spent on projects |
| 0740 | Study Tracker | Tracks study hours and topics |
| 0741 | Reading Tracker | Tracks books and pages read |
| 0742 | Workout Tracker | Logs exercises, sets and reps |
| 0743 | Step Tracker | Reports daily steps from a wearable |
| 0744 | Running Tracker | Tracks runs, pace and distance |
| 0745 | Cycling Tracker | Tracks rides and routes |
| 0746 | Sleep Tracker | Tracks sleep hours and quality |
| 0747 | Heart Rate Tracker | Reports heart rate from a wearable |
| 0748 | Blood Pressure Logger | Logs blood pressure readings |
| 0749 | Blood Sugar Logger | Logs glucose readings |
| 0750 | Weight Tracker | Tracks weight trends |

<a id="health-home-inventory"></a>
## Health, Household Inventory & Ownership

**Section:** TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT)  
**Purpose:** Nutrition and health logs, home inventory, lending, warranties, and recurring costs.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0751 | Calorie Tracker | Logs meals and calories |
| 0752 | Water Intake Tracker | Tracks how much water you drink |
| 0753 | Period Tracker | Tracks cycles privately |
| 0754 | Symptom Tracker | Logs symptoms for doctor visits |
| 0755 | Medicine Stock Tracker | Warns when medicines run low |
| 0756 | Vaccination Tracker | Tracks vaccine schedules for family |
| 0757 | Mood Tracker | Shows mood patterns over time |
| 0758 | Weekly Report Maker | Sends a weekly report of your health, money and time |
| 0759 | Life Dashboard | Shows all your tracked numbers on one screen |
| 0760 | Weather Tracker | Tracks weather where you and family are |
| 0761 | Rain Tracker | Warns when rain is about to start |
| 0762 | Air Quality Tracker | Tracks pollution levels |
| 0763 | Pollen Tracker | Warns on high pollen days |
| 0764 | UV Tracker | Warns when sun exposure is high |
| 0765 | Room Climate Tracker | Tracks room temperature and humidity |
| 0766 | Plant Health Tracker | Tracks soil moisture with sensors |
| 0767 | Fridge Inventory Tracker | Tracks food in your fridge and expiry |
| 0768 | Pantry Tracker | Tracks groceries at home |
| 0769 | Inventory Tracker | Tracks items in your home or shop |
| 0770 | Lending Tracker | Remembers what you lent and to whom |
| 0771 | Borrowing Tracker | Remembers what you borrowed |
| 0772 | Debt Tracker | Tracks who owes whom money |
| 0773 | Shared Expense Tracker | Splits trip or flat expenses |
| 0774 | Subscription Tracker | Tracks recurring payments |
| 0775 | Warranty Tracker | Tracks warranty end dates |

<a id="device-work-environment"></a>
## Device, Work & Environment Tracking

**Section:** TRACKER & MONITOR (YOUR OWN THINGS, WITH CONSENT)  
**Purpose:** Device and server status, applications, business signals, weather, and environmental alerts.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0776 | Device Health Tracker | Tracks battery health of your devices |
| 0777 | Weather Station Reader | Reads data from your own home weather station |
| 0778 | Server Tracker | Tracks your servers' health |
| 0779 | Domain Expiry Tracker | Warns before your domains expire |
| 0780 | GitHub Activity Tracker | Reports activity on your repositories |
| 0781 | Build Status Tracker | Reports failing builds |
| 0782 | Job Application Tracker | Tracks jobs you applied to |
| 0783 | Exam Result Tracker | Watches for results to be published |
| 0784 | Admission Tracker | Tracks college application status |
| 0785 | Government Application Tracker | Tracks passport or document applications |
| 0786 | Complaint Status Tracker | Tracks complaint ticket progress |
| 0787 | Package Delivery Predictor | Predicts when a parcel will arrive |
| 0788 | Sports Score Tracker | Tracks live scores of your teams |
| 0789 | Match Schedule Tracker | Tracks upcoming matches |
| 0790 | Release Tracker | Tracks release dates of movies, games and shows |
| 0791 | Episode Tracker | Tracks which episodes you watched |
| 0792 | Ticket Availability Tracker | Alerts when tickets become available |
| 0793 | Sale Tracker | Tracks big sales and offers |
| 0794 | Coupon Tracker | Tracks coupons before they expire |
| 0795 | News Topic Tracker | Tracks news about a company or topic |
| 0796 | Keyword Alert Tracker | Alerts when a keyword appears online |
| 0797 | Brand Mention Tracker | Tracks mentions of your business |
| 0798 | Satellite Pass Tracker | Tracks satellites passing overhead |
| 0799 | Earthquake Tracker | Tracks earthquakes worldwide |
| 0800 | Wildfire Tracker | Tracks fires near you |

<a id="personal-finance"></a>
## Personal Finance & Small-Business Accounting

**Section:** FINANCE, BUSINESS & CAREER  
**Purpose:** Budgets, savings, investing, loans, taxes, invoicing, bookkeeping, and pricing.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0801 | Budget Planner | Builds a monthly budget from your income |
| 0802 | Spending Analyst | Explains where your money went |
| 0803 | Savings Coach | Suggests ways to save more each month |
| 0804 | Savings Goal Planner | Plans how to save for a big purchase |
| 0805 | Emergency Fund Planner | Calculates how much emergency money you need |
| 0806 | Investment Explainer | Explains stocks, funds and bonds simply |
| 0807 | SIP Calculator | Calculates future value of monthly investments |
| 0808 | Loan Calculator | Calculates EMI and total interest |
| 0809 | Loan Comparer | Compares loan offers |
| 0810 | Credit Card Advisor | Explains card fees and rewards |
| 0811 | Interest Calculator | Calculates simple and compound interest |
| 0812 | Retirement Planner | Estimates savings needed to retire |
| 0813 | Tax Estimator | Estimates income tax |
| 0814 | Tax Filing Guide | Explains how to file returns step by step |
| 0815 | Tax Document Collector | Gathers documents needed for tax filing |
| 0816 | Invoice Maker | Creates professional invoices |
| 0817 | Invoice Tracker | Tracks unpaid invoices |
| 0818 | Payment Reminder Sender | Reminds clients about due payments |
| 0819 | Receipt Scanner | Reads receipts into expense records |
| 0820 | Accounting Helper | Keeps simple books for a small business |
| 0821 | GST Helper | Explains GST rules and calculates tax |
| 0822 | Payroll Helper | Calculates salaries and deductions |
| 0823 | Price Setter | Helps price a product or service |
| 0824 | Profit Calculator | Calculates margins and profit |
| 0825 | Break-even Calculator | Tells how many sales cover costs |

<a id="business-growth"></a>
## Business Planning, Marketing & Customers

**Section:** FINANCE, BUSINESS & CAREER  
**Purpose:** Business plans, market research, branding, campaigns, sales, leads, and customer operations.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0826 | Business Planner | Writes a business plan |
| 0827 | Startup Advisor | Guides idea validation and first steps |
| 0828 | Market Researcher | Researches market size and competitors |
| 0829 | Competitor Watcher | Tracks competitor prices and launches |
| 0830 | Customer Researcher | Summarizes what customers want from reviews |
| 0831 | Business Name Generator | Suggests business names and checks domains |
| 0832 | Logo Brief Writer | Writes design briefs for logos |
| 0833 | Brand Voice Writer | Defines how a brand should sound |
| 0834 | Marketing Planner | Plans marketing campaigns |
| 0835 | Ad Copywriter | Writes ads for social media and search |
| 0836 | Email Marketer | Writes marketing email campaigns |
| 0837 | SEO Writer | Writes search-friendly website content |
| 0838 | Product Description Writer | Writes shop listings |
| 0839 | Sales Script Writer | Writes sales pitches |
| 0840 | Lead Organizer | Tracks potential customers |
| 0841 | CRM Assistant | Logs customer calls and follow-ups |
| 0842 | Customer Support Agent | Answers customer questions automatically |
| 0843 | FAQ Builder | Builds FAQs from common questions |
| 0844 | Order Manager | Tracks orders for a small shop |
| 0845 | Stock Reorder Alerter | Alerts when stock runs low |
| 0846 | Supplier Comparer | Compares supplier quotes |
| 0847 | Quotation Maker | Creates price quotations |
| 0848 | Contract Explainer | Explains contract terms simply |
| 0849 | Contract Drafter | Drafts simple agreements for review |
| 0850 | Meeting Scheduler for Clients | Books client meetings |

<a id="business-career"></a>
## Business Delivery & Career Growth

**Section:** FINANCE, BUSINESS & CAREER  
**Purpose:** Projects, teams, recruiting, career documents, job search, and professional advancement.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0851 | Proposal Writer | Writes project proposals |
| 0852 | Pitch Deck Maker | Builds investor pitch decks |
| 0853 | Financial Report Maker | Summarizes monthly business numbers |
| 0854 | KPI Reporter | Reports key business metrics |
| 0855 | Survey Maker | Creates customer surveys |
| 0856 | Survey Analyzer | Summarizes survey results |
| 0857 | Project Manager | Tracks project tasks and deadlines |
| 0858 | Team Task Assigner | Assigns tasks to team members |
| 0859 | Standup Summarizer | Summarizes team updates |
| 0860 | Workload Balancer | Spots overloaded team members |
| 0861 | Resume Writer | Writes and improves your resume |
| 0862 | Cover Letter Writer | Writes tailored cover letters |
| 0863 | LinkedIn Optimizer | Improves your LinkedIn profile |
| 0864 | Job Matcher | Matches your skills to job posts |
| 0865 | Skill Gap Finder | Lists skills needed for your dream job |
| 0866 | Career Coach | Advises on career moves |
| 0867 | Salary Researcher | Finds typical salaries for a role |
| 0868 | Salary Negotiation Coach | Practises salary negotiation |
| 0869 | Interview Question Predictor | Predicts likely interview questions |
| 0870 | Aptitude Test Coach | Practises aptitude and reasoning tests |
| 0871 | Portfolio Builder | Builds an online portfolio |
| 0872 | Freelance Finder | Finds freelance gigs |
| 0873 | Freelance Rate Advisor | Suggests what to charge clients |
| 0874 | Contract Renewal Reminder | Reminds you before client contracts end |
| 0875 | Internship Finder | Finds internships for students |

<a id="learning-finance"></a>
## Learning, Reporting & Financial Decisions

**Section:** FINANCE, BUSINESS & CAREER  
**Purpose:** Career learning, business reports, finance analysis, insurance, and income planning.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0876 | Hackathon Finder | Finds hackathons and competitions |
| 0877 | Certification Advisor | Suggests useful certifications |
| 0878 | Learning Path Planner | Plans what to learn and in what order |
| 0879 | Workplace Writer | Writes reports and memos |
| 0880 | Presentation Maker | Creates slide presentations |
| 0881 | Spreadsheet Builder | Builds spreadsheets from a description |
| 0882 | Document Formatter | Formats documents neatly |
| 0883 | Minutes Writer | Writes formal meeting minutes |
| 0884 | Policy Writer | Drafts company policies |
| 0885 | Job Description Writer | Writes job postings |
| 0886 | Candidate Screener | Summarizes resumes against a job description |
| 0887 | Onboarding Guide | Walks new team members through setup |
| 0888 | Performance Review Writer | Helps write fair reviews |
| 0889 | Expense Report Maker | Builds expense reports from receipts |
| 0890 | Travel Expense Tracker | Tracks business trip costs |
| 0891 | Tender Finder | Finds public tenders for your business |
| 0892 | Grant Finder | Finds business grants |
| 0893 | Bank Statement Analyzer | Summarizes bank statements |
| 0894 | Cashback Maximizer | Tells which card or app gives the best cashback |
| 0895 | Refund Claimer | Drafts refund requests |
| 0896 | Insurance Comparer | Compares insurance plans |
| 0897 | Policy Renewal Reminder | Reminds you before insurance renews |
| 0898 | Net Worth Calculator | Calculates your total net worth |
| 0899 | Financial Literacy Tutor | Teaches money basics |
| 0900 | Side Income Advisor | Suggests legal ways to earn extra money |

<a id="health-home-travel"></a>
## Health, Home Automation & Trip Planning

**Section:** HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN  
**Purpose:** Personal health guidance, smart-home control, and trip/route planning.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0901 | Symptom Explainer | Explains symptoms and when to see a doctor |
| 0902 | Doctor Finder | Finds doctors by speciality nearby |
| 0903 | Appointment Booker | Books doctor appointments |
| 0904 | Medical Report Explainer | Explains lab reports in simple words |
| 0905 | Workout Planner | Creates exercise plans |
| 0906 | Yoga Guide | Talks you through yoga poses |
| 0907 | Meditation Guide | Leads guided meditation |
| 0908 | Breathing Coach | Leads breathing exercises |
| 0909 | Diet Planner | Creates diet plans for your goals |
| 0910 | Smart Light Controller | Turns lights on, off or dims them |
| 0911 | Smart Fan and AC Controller | Controls fans and air conditioners |
| 0912 | Smart Plug Controller | Turns appliances on or off |
| 0913 | TV Controller | Controls the TV and switches channels |
| 0914 | Scene Creator | Sets a mood like movie, party or study mode |
| 0915 | Robot Vacuum Controller | Starts or stops the robot vacuum |
| 0916 | Geyser Controller | Turns the water heater on before your bath |
| 0917 | Curtain Controller | Opens and closes smart curtains |
| 0918 | Energy Saver | Turns off devices nobody is using |
| 0919 | Trip Planner | Plans a full trip itinerary |
| 0920 | Flight Finder | Finds cheap flights |
| 0921 | Hotel Finder | Finds hotels by budget and rating |
| 0922 | Train Ticket Helper | Finds trains and seat availability |
| 0923 | Route Planner | Gives directions by car, bike, bus or walking |
| 0924 | Visa Guide | Explains visa requirements |
| 0925 | Local Guide | Suggests things to do in a city |

<a id="travel-media-creative"></a>
## Travel, Media & Creative Studio

**Section:** HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN  
**Purpose:** Travel language, music/video/media control, books, games, and creative production.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0926 | Phrasebook | Teaches useful phrases for travel |
| 0927 | Budget Travel Advisor | Finds cheap ways to travel |
| 0928 | Music Player | Plays songs, albums and playlists |
| 0929 | Music Recommender | Recommends music for your mood |
| 0930 | Podcast Player | Plays and follows podcasts |
| 0931 | Radio Player | Plays internet radio stations |
| 0932 | YouTube Controller | Searches and plays YouTube videos |
| 0933 | Media Key Controller | Plays, pauses and skips tracks |
| 0934 | Movie Recommender | Recommends movies and shows |
| 0935 | Book Recommender | Recommends books |
| 0936 | Audiobook Reader | Reads e-books aloud |
| 0937 | Game Partner | Plays word games and quizzes |
| 0938 | Chess Partner | Plays and teaches chess |
| 0939 | Riddle Master | Asks riddles |
| 0940 | Story Writer | Writes short stories |
| 0941 | Poet | Writes poems on any topic |
| 0942 | Songwriter | Writes song lyrics |
| 0943 | Screenplay Writer | Writes video and film scripts |
| 0944 | Comic Idea Maker | Creates comic strip ideas |
| 0945 | Image Generator | Creates images from a description |
| 0946 | Image Editor | Removes backgrounds and enhances photos |
| 0947 | Photo Organizer | Sorts photos by people, place and date |
| 0948 | Meme Maker | Makes memes from your ideas |
| 0949 | Thumbnail Maker | Designs YouTube thumbnails |
| 0950 | Video Editor | Trims, joins and adds captions to videos |

<a id="video-home-learning"></a>
## Video, Home Projects & Learning

**Section:** HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN  
**Purpose:** Video tools, design, home projects, personal care, parenting, and structured learning.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0951 | Subtitle Maker | Creates subtitles for videos |
| 0952 | Voiceover Maker | Creates voiceovers from text |
| 0953 | Music Generator | Creates background music |
| 0954 | Sound Effect Finder | Finds free sound effects |
| 0955 | Infographic Maker | Turns facts into simple infographics |
| 0956 | Poster Designer | Designs posters and flyers |
| 0957 | Colour Palette Maker | Suggests matching colour schemes |
| 0958 | Interior Design Advisor | Suggests room layouts and decor |
| 0959 | Garden Planner | Plans what to plant and when |
| 0960 | DIY Guide | Explains home repair projects step by step |
| 0961 | Car Problem Diagnoser | Explains car warning lights and noises |
| 0962 | Appliance Troubleshooter | Helps fix common appliance problems |
| 0963 | Fashion Advisor | Suggests style tips |
| 0964 | Skincare Advisor | Suggests a simple skincare routine |
| 0965 | Hair Care Advisor | Suggests hair care tips |
| 0966 | Parenting Advisor | Gives parenting tips by child age |
| 0967 | Kids Learning Buddy | Teaches kids with games |
| 0968 | Exam Planner | Plans revision before exams |
| 0969 | Revision Scheduler | Schedules spaced-repetition reviews so you remember longer |
| 0970 | Language Course | Runs daily lessons in a new language |
| 0971 | Coding Teacher | Teaches programming from zero |
| 0972 | Music Teacher | Teaches music theory and instruments |
| 0973 | Drawing Teacher | Teaches drawing step by step |
| 0974 | Elocution Coach | Helps children practise recitation |
| 0975 | Memory Trainer | Trains memory with games |

<a id="life-enrichment"></a>
## Brain Games, Lifestyle & Local Services

**Section:** HEALTH, HOME, TRAVEL, LEARNING, CREATIVE & FUN  
**Purpose:** Puzzles, culture, environment, pets, local services, shopping, and event bookings.  
**Subpowers:** 25

| ID | Subpower | What it does |
| --- | --- | --- |
| 0976 | Brain Trainer | Runs puzzles to keep your mind sharp |
| 0977 | Typing Speed Tester | Tests your typing speed |
| 0978 | General Knowledge Quizzer | Runs daily GK quizzes |
| 0979 | Philosophy Partner | Discusses big questions about life |
| 0980 | Religious Calendar Reader | Tells festivals and auspicious dates |
| 0981 | Horoscope Reader | Reads daily horoscopes for fun |
| 0982 | Astronomy Night Planner | Plans the best night to stargaze |
| 0983 | Weather Outfit Advisor | Tells whether to carry an umbrella or jacket |
| 0984 | Charity Matcher | Suggests causes to support |
| 0985 | Volunteer Finder | Finds volunteering opportunities |
| 0986 | Eco Coach | Suggests ways to reduce waste and energy |
| 0987 | Carbon Footprint Calculator | Estimates your carbon footprint |
| 0988 | Recycling Guide | Tells how to recycle an item |
| 0989 | Pet Trainer | Gives pet training tips |
| 0990 | Pet Health Advisor | Explains pet symptoms and when to see a vet |
| 0991 | Vehicle Service Booker | Books car or bike servicing |
| 0992 | Home Service Booker | Books plumbers, electricians and cleaners |
| 0993 | Grocery Orderer | Orders groceries from your list |
| 0994 | Food Orderer | Orders food from apps with your confirmation |
| 0995 | Restaurant Booker | Books restaurant tables |
| 0996 | Movie Ticket Booker | Books movie tickets |
| 0997 | Event Ticket Booker | Books concert and event tickets |
| 0998 | Weekend Planner | Suggests weekend plans from weather, budget and interests |
| 0999 | Board Game Referee | Explains rules and keeps score in board games |
| 1000 | Karaoke Host | Plays karaoke tracks with lyrics on screen |
