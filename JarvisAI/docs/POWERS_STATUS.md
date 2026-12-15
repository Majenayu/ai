# Section 1 Powers Status (0001–0100)

Generated: 2026-12-15 23:00:20

## Summary

- **WORKING:** 88
- **NEEDS SETUP:** 0
- **NEEDS HARDWARE:** 1
- **NOT POSSIBLE FREE:** 0
- **BROKEN:** 11
- **Total audited:** 100

## Results

| ID | Power | Plugin/tool | Example phrase | Status | Evidence | What's missing |
| --- | --- | --- | --- | --- | --- | --- |
| 0001 | Personal Assistant | `core/chat_with_ai` | What is the capital of Japan? | **WORKING** | reply=Tokyo is the capital of Japan. |  |
| 0002 | Calendar Keeper | `calendar/create_calendar_event` | Schedule team sync on 2026-12-16 at 10:00 | **WORKING** | tool=create_calendar_event, db_rows=1 |  |
| 0003 | Meeting Rescheduler | `calendar/reschedule_meeting` | Reschedule meeting Project Review to 2026-12-16 at 15:00 | **BROKEN** | routed_tools=['reschedule_meeting']; reply=Please say yes to reschedule meeting Project Review and notify attendees, or no | Routing did not execute reschedule_meeting. |
| 0004 | Clash Detector | `calendar/detect_calendar_clashes` | Check my calendar for clashes on 2026-12-16 | **WORKING** | tool=detect_calendar_clashes output=Calendar clash detected: Overlap A overlaps with Overlap B. Calendar c |  |
| 0005 | Slot Finder | `calendar/find_free_slot` | Find a free 30 minute slot on 2026-12-15 | **WORKING** | tool=find_free_slot output=Free slot on 2026-12-15: 09:00 to 09:30. Free slot on 2026-12-15: 09:0 |  |
| 0006 | Time Reminder | `reminders/set_time_reminder` | Remind me in 5 minutes to call mom | **WORKING** | tool=set_time_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0007 | Location Reminder | `reminders/set_location_reminder` | Remind me when I arrive at home to take the keys | **NEEDS HARDWARE** | tool=set_location_reminder ran: Saved location reminder when you arrive at home: take the keys. Saved | Windows desktop lacks GPS/geofencing hardware for automatic arrival/departure triggers. |
| 0008 | Recurring Reminder | `reminders/set_recurring_reminder` | Remind me daily at 09:00 to review my schedule | **WORKING** | tool=set_recurring_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0009 | Snooze Handler | `reminders/snooze_reminder` | Snooze my reminder for 15 minutes | **WORKING** | tool=snooze_reminder output=Snoozed 'QA test reminder' for 15 minutes. Snoozed 'QA test reminder' |  |
| 0010 | Alarm Clock | `reminders/manage_alarm` | List my alarms | **WORKING** | tool=manage_alarm output=Active alarms: 2026-12-16 07:00 (Morning). Active alarms: 2026-12-16 0 |  |
| 0011 | Gentle Waker | `reminders/gentle_wake_alarm` | Set a gentle wake alarm for 07:00 | **WORKING** | tool=gentle_wake_alarm, db_rows=1, scheduled_jobs=1 |  |
| 0012 | Multi Timer | `reminders/manage_timer` | List active timers | **WORKING** | tool=manage_timer output=Active timers: pasta: 300s left. Active timers: pasta: 300s left. |  |
| 0013 | Stopwatch | `reminders/stopwatch_action` | Start stopwatch | **BROKEN** | routed_tools=['stopwatch_action']; reply=Stopwatch 'default' has not been started. | Routing did not execute stopwatch_action. |
| 0014 | To-Do Keeper | `tasks/manage_todo` | Show my to do list | **WORKING** | tool=manage_todo output=Open tasks: Submit expense report, Clean desk. Open tasks: Submit expe |  |
| 0015 | Priority Sorter | `tasks/sort_tasks_by_priority` | Sort my tasks by priority | **WORKING** | tool=sort_tasks_by_priority output=Prioritized tasks: [high] Submit expense report; [low] Clean desk. Pri |  |
| 0016 | Task Breaker | `tasks/break_down_task` | Break down my tax filing task | **WORKING** | tool=break_down_task, db_rows=1 |  |
| 0017 | Due Today Reader | `tasks/read_due_today` | What tasks are due today? | **WORKING** | tool=read_due_today output=Due today: Submit expense report, Clean desk. Due today: Submit expens |  |
| 0018 | Task Roller | `tasks/roll_unfinished_tasks` | Roll unfinished tasks to tomorrow | **WORKING** | tool=roll_unfinished_tasks output=Rolled 2 unfinished task(s) to 2026-12-16. Rolled 2 unfinished task(s) |  |
| 0019 | Shopping List Keeper | `tasks/manage_shopping_list` | Read my shopping list | **WORKING** | tool=manage_shopping_list output=Shopping list: Bread (1 loaf). Shopping list: Bread (1 loaf). |  |
| 0020 | Restock Noter | `tasks/note_restock` | We ran out of milk | **WORKING** | tool=note_restock, db_rows=1 |  |
| 0021 | Voice Note Taker | `personal_notes/take_voice_note` | Take a quick note: remember to renew gym membership | **WORKING** | tool=take_voice_note, db_rows=1 |  |
| 0022 | Note Searcher | `personal_notes/search_notes` | Search my personal notes for Project Alpha | **BROKEN** | routed_tools=['search_web']; reply=Searching the web for my personal notes for project alpha. | Routing did not execute search_notes. |
| 0023 | Note Cleaner | `personal_notes/clean_note` | Clean up my last note | **BROKEN** | tool=clean_note output=Cleaned note into 2 point(s). Cleaned note into 2 point(s). | Expected 'Call Sam' in tool output. |
| 0024 | Journal Prompter | `personal_notes/journal_entry` | Give me today's journal prompt | **WORKING** | tool=journal_entry output=What is one thing you are grateful for today? What is one thing you ar |  |
| 0025 | Memory Lane Guide | `personal_notes/memory_lane` | Show my memory lane for today | **WORKING** | tool=memory_lane output=On 2025-12-15: Visited the botanical gardens. On 2025-12-15: Visited t |  |
| 0026 | Morning Briefer | `briefings/morning_briefing` | Give me my morning briefing | **WORKING** | tool=morning_briefing output=Good morning. Today is Tuesday, December 15. Weather in your area is 2 |  |
| 0027 | Evening Briefer | `briefings/evening_briefing` | Give me my evening briefing | **WORKING** | tool=evening_briefing output=Evening recap. No completed items recorded for today. Tomorrow is curr |  |
| 0028 | Weekly Planner | `briefings/weekly_planner` | Plan my week around finishing report and exercise | **WORKING** | tool=weekly_planner, verified briefings_state.json |  |
| 0029 | Goal Coach | `habits/manage_goals` | Check my goals | **WORKING** | tool=manage_goals output=Goals: Run 5K (40%). Goals: Run 5K (40%). |  |
| 0030 | Habit Coach | `habits/track_habit` | Check my habit streaks | **WORKING** | tool=track_habit output=Read 20 pages: 0 day streak Read 20 pages: 0 day streak |  |
| 0031 | Pomodoro Timer | `habits/pomodoro_timer` | Start a pomodoro session | **WORKING** | tool=pomodoro_timer, db_rows=1 |  |
| 0032 | Distraction Blocker | `briefings/distraction_blocker` | Start distraction blocker for 25 minutes | **BROKEN** | routed_tools=['distraction_blocker']; reply=I couldn't complete that action because notify_gui() got an unexpected keyword a | Routing did not execute distraction_blocker. |
| 0033 | Routine Runner | `briefings/run_routine` | Run my good morning routine | **BROKEN** | routed_tools=['run_routine']; reply=I couldn't complete that action because notify_gui() got an unexpected keyword a | Routing did not execute run_routine. |
| 0034 | Work Mode Starter | `briefings/start_work_mode` | Start work mode | **WORKING** | tool=start_work_mode output=Work Mode started for: chrome, vscode, terminal, explorer, notepad. Wo |  |
| 0035 | Bedtime Routine Runner | `briefings/bedtime_routine` | Start bedtime routine | **BROKEN** | routed_tools=['bedtime_routine']; reply=I couldn't complete that action because notify_gui() got an unexpected keyword a | Routing did not execute bedtime_routine. |
| 0036 | Birthday Keeper | `memory/birthday_keeper` | Check upcoming birthdays | **WORKING** | tool=birthday_keeper output=Saved dates: Priya (birthday: 12-30). Saved dates: Priya (birthday: 12 |  |
| 0037 | Gift Advisor | `memory/gift_advisor` | Suggest a gift for Rohan | **WORKING** | tool=gift_advisor output=Gift ideas for Rohan: Quality gear or book related to hiking. Gift ide |  |
| 0038 | Contact Saver | `memory/manage_contacts` | List my contacts | **WORKING** | tool=manage_contacts output=Contacts: Rohan. Contacts: Rohan. |  |
| 0039 | Relationship Memory | `memory/relationship_memory` | How do I know Sam? | **WORKING** | tool=relationship_memory output=You know Sam: college roommate. You know Sam: college roommate. |  |
| 0040 | Fact Memory | `memory/fact_memory` | List my remembered facts | **WORKING** | tool=fact_memory output=Remembered facts: locker code: 4829. Remembered facts: locker code: 48 |  |
| 0041 | Forget Command | `memory/forget_memory` | Forget my locker code | **WORKING** | tool=forget_memory output=Forgot 'locker code'. Forgot 'locker code'. |  |
| 0042 | Item Location Memory | `memory/item_location_memory` | Where did I put my keys? | **WORKING** | tool=item_location_memory output=You left your keys at: on the hallway hook. You left your keys at: on |  |
| 0043 | Password Reminder | `memory/open_password_manager` | Open my password manager | **BROKEN** | routed_tools=['open_password_manager']; reply=Could not launch keepassxc. Check that it is installed. | Routing did not execute open_password_manager. |
| 0044 | Document Keeper | `memory/document_expiry_keeper` | Check my document expiry dates | **WORKING** | tool=document_expiry_keeper output=Document alert: Passport expires in 10 day(s). Document alert: Passpor |  |
| 0045 | Bill Reminder | `reminders/set_bill_reminder` | Remind me about my electric bill due 2026-12-20 | **WORKING** | tool=set_bill_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0046 | Free Trial Guard | `reminders/set_trial_guard` | Watch my streaming free trial ending 2026-12-25 | **WORKING** | tool=set_trial_guard, db_rows=1, scheduled_jobs=1 |  |
| 0047 | Deadline Guard | `reminders/deadline_countdown` | Check my deadlines | **WORKING** | tool=deadline_countdown output=Deadlines: Tax filing in 14 day(s). Deadlines: Tax filing in 14 day(s) |  |
| 0048 | Party Planner | `briefings/plan_party` | Plan a birthday party | **WORKING** | tool=plan_party, verified briefings_state.json |  |
| 0049 | Invitation Sender | `briefings/send_invitation` | Send party invitations for Summer BBQ to Alice and Bob | **BROKEN** | routed_tools=['send_invitation']; reply=Please say yes to send invitations for Summer BBQ, or no to cancel. I couldn't c | Routing did not execute send_invitation. |
| 0050 | Meal Planner | `cooking/plan_weekly_meals` | Plan my meals for the week | **WORKING** | tool=plan_weekly_meals, verified cooking_state.json |  |
| 0051 | Grocery List Builder | `cooking/build_grocery_list` | Build a grocery list from my meal plan | **WORKING** | tool=build_grocery_list output=Grocery list (10 items): eggs, milk, cheese, spinach, butter, pasta, t |  |
| 0052 | Cooking Step Reader | `cooking/read_recipe_step` | Read the next recipe step | **WORKING** | tool=read_recipe_step output=Step 2 of 2: Cook in butter Step 2 of 2: Cook in butter |  |
| 0053 | Recipe Scaler | `cooking/scale_recipe` | Scale a 2-serving recipe of 100 g flour for 6 people | **WORKING** | tool=scale_recipe output=Scaled for 6 servings: 300 g flour. Scaled for 6 servings: 300 g flour |  |
| 0054 | Fridge Chef | `cooking/fridge_chef` | What can I cook with eggs, spinach, and cheese? | **WORKING** | tool=fridge_chef output=You can make Omelette (missing milk, cheese, butter). You can make Ome |  |
| 0055 | Kitchen Helper | `cooking/convert_kitchen_units` | Convert 350 F to C | **WORKING** | tool=convert_kitchen_units output=350 F is 176.67 C. 350 F is 176.67 C. |  |
| 0056 | Laundry Helper | `household/laundry_helper` | How do I remove a coffee stain? | **WORKING** | tool=laundry_helper output=Blot immediately with cold water, apply mild liquid detergent or vineg |  |
| 0057 | Cleaning Planner | `household/cleaning_planner` | Show this week's chore rotation | **WORKING** | tool=cleaning_planner output=Chore assignments: Dishes: Alex; Vacuum: Sam. Chore assignments: Dishe |  |
| 0058 | Packing Helper | `household/packing_helper` | Build a packing list for a 4 day business trip to Berlin | **WORKING** | tool=packing_helper output=Packing list for 4 day(s) in Berlin (mild, business): 4x tops, 4x unde |  |
| 0059 | Move Planner | `household/move_planner` | Check my house move checklist | **WORKING** | tool=move_planner output=5 move step(s) remaining; next: Declutter and donate unused items. 5 m |  |
| 0060 | Wardrobe Advisor | `household/wardrobe_advisor` | What should I wear today? | **WORKING** | tool=wardrobe_advisor output=For casual at 22C: wear jeans or chinos with a comfortable shirt. Ligh |  |
| 0061 | Pros and Cons Weigher | `utilities/pros_cons_weigher` | Weigh pros and cons of remote work | **WORKING** | tool=pros_cons_weigher output=For remote work: 0 pro(s) and 0 con(s). Pros and cons are evenly balan |  |
| 0062 | Random Picker | `utilities/random_picker` | Flip a coin | **WORKING** | tool=random_picker output=Coin flip: Tails. Coin flip: Tails. |  |
| 0063 | Daily Quote Giver | `utilities/daily_quote` | Give me a daily quote | **WORKING** | tool=daily_quote output=Clarity precedes mastery: start with the next concrete action. Clarity |  |
| 0064 | Energy Planner | `briefings/energy_planner` | Schedule my hard tasks code review and writing for peak energy | **WORKING** | tool=energy_planner output=Energy schedule: 09:00: code review; 10:00: writing. Energy schedule: |  |
| 0065 | Etiquette Advisor | `utilities/etiquette_advisor` | How do I politely decline an invite? | **WORKING** | tool=etiquette_advisor output=Thank them warmly, state clearly that you cannot make it without over- |  |
| 0066 | Name Pronouncer | `utilities/name_pronouncer` | How do you pronounce Siobhan? | **WORKING** | tool=name_pronouncer output=Siobhan is pronounced: shiv-AWN. Siobhan is pronounced: shiv-AWN. |  |
| 0067 | Spelling Helper | `utilities/spelling_helper` | How do you spell rhythm? | **WORKING** | tool=spelling_helper output=rhythm is spelled: R, H, Y, T, H, M. rhythm is spelled: R, H, Y, T, H, |  |
| 0068 | Dictionary | `utilities/dictionary_lookup` | Define serendipity | **WORKING** | tool=dictionary_lookup output=serendipity: A combination of events which have come together by chanc |  |
| 0069 | Thesaurus | `utilities/thesaurus_lookup` | Give me synonyms for concise | **BROKEN** | tool=thesaurus_lookup output=For concise: synonyms are succinct, terse; antonyms are verbose. For concise: sy | Expected 'brief' in tool output. |
| 0070 | Unit Converter | `utilities/unit_converter` | Convert 10 km to miles | **WORKING** | tool=unit_converter output=10 km equals 6.2137 miles. 10 km equals 6.2137 miles. |  |
| 0071 | Currency Converter | `utilities/currency_converter` | Convert 100 USD to EUR | **WORKING** | tool=currency_converter output=100 USD is 93.17 EUR. 100 USD is 93.17 EUR. |  |
| 0072 | World Clock | `core/get_time` | What time is it? | **WORKING** | tool=get_time output=It's 11:00 PM. It's 11:00 PM. |  |
| 0073 | Time Zone Meeting Planner | `utilities/timezone_meeting_planner` | Find a meeting time between America/New_York and Asia/Kolkata | **WORKING** | tool=timezone_meeting_planner output=Best overlapping meeting window: America/New_York: 08:00, Asia/Kolkata |  |
| 0074 | Calculator | `utilities/voice_calculator` | Calculate 18 percent of 250 | **WORKING** | tool=voice_calculator output=The answer is 45. The answer is 45. |  |
| 0075 | Date Calculator | `utilities/date_calculator` | How many days between 2026-12-12 and 2027-01-01? | **WORKING** | tool=date_calculator output=There are 20 day(s) between 2026-12-12 and 2027-01-01. There are 20 da |  |
| 0076 | Age Calculator | `utilities/age_calculator` | Calculate age from 1995-05-12 | **WORKING** | tool=age_calculator output=Age is 31 year(s) and 7 month(s). Age is 31 year(s) and 7 month(s). |  |
| 0077 | Tip Calculator | `utilities/tip_calculator` | Split a 120 bill 3 ways with 15 percent tip | **WORKING** | tool=tip_calculator output=Tip is 18.00, total is 138.00, and each person pays 46.00. Tip is 18.0 |  |
| 0078 | Holiday Checker | `utilities/holiday_checker` | Check public holidays for US | **WORKING** | tool=holiday_checker output=US holidays in 2026: 2026-01-01: New Year's Day; 2026-07-04: Independe |  |
| 0079 | Anniversary Planner | `briefings/plan_anniversary` | Plan our anniversary for Maya on 2027-06-14 | **WORKING** | tool=plan_anniversary, verified briefings_state.json |  |
| 0080 | Calendar Importer | `calendar/import_calendar_ics` | Import calendar invite BEGIN:VEVENT SUMMARY:Dentist DTSTART:20270110T100000 END:VEVENT | **BROKEN** | routed_tools=['import_calendar_ics']; reply=Could not parse any events from the ICS text. | Routing did not execute import_calendar_ics. |
| 0081 | Pickup Reminder | `reminders/set_pickup_reminder` | Remind me to pick up the parcel at 16:00 | **WORKING** | tool=set_pickup_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0082 | Medicine Reminder | `health_reminders/medicine_reminder` | List my medicine reminders | **WORKING** | tool=medicine_reminder output=Medicine reminders: Vitamin D at 08:00. Medicine reminders: Vitamin D |  |
| 0083 | Water Reminder | `health_reminders/water_reminder` | Remind me to drink water every hour | **WORKING** | tool=water_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0084 | Posture Reminder | `health_reminders/posture_reminder` | Start posture reminders | **WORKING** | tool=posture_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0085 | Eye Care Reminder | `health_reminders/eye_care_reminder` | Start eye care reminders | **WORKING** | tool=eye_care_reminder, db_rows=1, scheduled_jobs=1 |  |
| 0086 | Sleep Coach | `habits/sleep_coach` | When should I sleep if I wake up at 06:30? | **WORKING** | tool=sleep_coach output=For a 06:30 wake-up (including 15 min to fall asleep), try going to be |  |
| 0087 | Plant Carer | `household/plant_carer` | Check which plants need water | **WORKING** | tool=plant_carer output=All tracked plants are hydrated. All tracked plants are hydrated. |  |
| 0088 | Pet Carer | `household/pet_carer` | Check my pet care reminders | **WORKING** | tool=pet_carer output=Pet care: Luna - Vet checkup. Pet care: Luna - Vet checkup. |  |
| 0089 | Car Care Reminder | `household/car_care_reminder` | Check car care reminders | **WORKING** | tool=car_care_reminder output=Car care: Oil change (2027-01-15). Car care: Oil change (2027-01-15). |  |
| 0090 | Home Maintenance Reminder | `household/home_maintenance_reminder` | Check home maintenance reminders | **WORKING** | tool=home_maintenance_reminder output=Home maintenance: Replace HVAC filter (2027-01-20). Home maintenance: |  |
| 0091 | Manual Finder | `household/manual_finder` | Find the manual for my washing machine | **WORKING** | tool=manual_finder output=Manual for washing machine: C:/Manuals/washer.pdf. Manual for washing |  |
| 0092 | Document Vault | `memory/document_vault` | List documents in my vault | **WORKING** | tool=document_vault output=Encrypted vault items: InsuranceCard. Encrypted vault items: Insurance |  |
| 0093 | Errand Batcher | `household/errand_batcher` | Batch my errands buy milk, buy medicine, drop parcel | **WORKING** | tool=errand_batcher output=Batched errands by stop: grocery: buy milk; pharmacy: buy medicine; po |  |
| 0094 | Daily Tip Giver | `utilities/daily_tip` | Give me today's tip | **WORKING** | tool=daily_tip output=Use the 2-minute rule: if a small task takes under two minutes, do it |  |
| 0095 | Word of the Day | `utilities/word_of_the_day` | What is the word of the day? | **WORKING** | tool=word_of_the_day output=Word of the day: pragmatic — dealing with things sensibly and realisti |  |
| 0096 | Family Calendar Keeper | `calendar/manage_family_calendar` | Show the family calendar | **WORKING** | tool=manage_family_calendar output=Family calendar: Family dinner (Everyone) at 2026-12-16T19:00:00. Fami |  |
| 0097 | Chore Reward Tracker | `tasks/chore_reward_tracker` | Check Maya's chore points | **WORKING** | tool=chore_reward_tracker output=Maya has 20 chore point(s). Maya has 20 chore point(s). |  |
| 0098 | Guest Helper | `privacy/guest_wifi_helper` | Share guest wifi | **WORKING** | tool=guest_wifi_helper output=Guest Wi-Fi details for SundayGuest are shown on screen. Guest Wi-Fi d |  |
| 0099 | Voice Profile Manager | `privacy/voice_profile_manager` | Who is the current profile? | **WORKING** | tool=voice_profile_manager output=Active profile is Default. Active profile is Default. |  |
| 0100 | Privacy Switch | `privacy/privacy_switch` | Turn on privacy switch | **WORKING** | tool=privacy_switch output=Privacy switch enabled. Microphone capture is completely stopped. Priv |  |
