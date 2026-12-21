# Cybersecurity plugin (Aegis) — coverage 0501-0600

Defensive only. 37 tools, list_ids exactly 501-600.
Kinds: **real** = performs a local/read-only check or action (approval-gated if confirm/dangerous);
**guide** = structured steps (external service/hardware/human action needed);
**needs-setup** = honest setup result until key/dependency/hardware exists.

## COVERAGE

| ID | Ability | Tool | Kind |
|---|---|---|---|
| 0501 | Ethical Hacker | `security_posture_check` | real |
| 0502 | Network Scanner | `network_devices` | real |
| 0503 | Unknown Device Alerter | `network_devices` | real |
| 0504 | Router Auditor | `router_wifi_guide` | guide |
| 0505 | Open Port Checker | `open_ports_check` | real |
| 0506 | Firewall Manager | `firewall_adjust` | real-dangerous |
| 0507 | Antivirus Runner | `defender_scan` | real-confirm |
| 0508 | Malware Explainer | `threat_intel` | real+guide |
| 0509 | Quarantine Manager | `defender_scan` | real-confirm |
| 0510 | Suspicious Process Spotter | `suspicious_processes` | real |
| 0511 | Startup Threat Checker | `startup_entries_check` | real |
| 0512 | Browser Extension Auditor | `browser_extensions_audit` | real |
| 0513 | Password Strength Checker | `password_strength_check` | real |
| 0514 | Password Generator | `password_generator` | real |
| 0515 | Breach Checker | `breach_check` | real/needs-setup |
| 0516 | Reused Password Finder | `password_strength_check` | real |
| 0517 | Two-Factor Coach | `account_security_guide` | guide |
| 0518 | Recovery Code Keeper | `account_security_guide` | guide |
| 0519 | Account Auditor | `account_security_guide` | guide |
| 0520 | Privacy Settings Auditor | `account_security_guide` | guide |
| 0521 | App Permission Auditor | `app_permissions_audit` | real+guide |
| 0522 | Webcam Guard | `app_permissions_audit` | real+guide |
| 0523 | Microphone Guard | `app_permissions_audit` | real+guide |
| 0524 | Phishing Link Checker | `phishing_check` | real |
| 0525 | Scam Message Detector | `phishing_check` | real |
| 0526 | Fake Website Detector | `phishing_check` | real |
| 0527 | Download Scanner | `download_safety_check` | real |
| 0528 | Email Header Analyzer | `email_header_analyze` | real |
| 0529 | Attachment Sandbox | `attachment_safety` | real |
| 0530 | Encryption Helper | `file_encryption_helper` | real-confirm/needs-setup |
| 0531 | Secure Deleter | `secure_delete` | real-dangerous |
| 0532 | Disk Encryption Checker | `disk_backup_check` | real |
| 0533 | Backup Integrity Checker | `disk_backup_check` | real |
| 0534 | Ransomware Guard | `disk_backup_check` | real |
| 0535 | VPN Manager | `vpn_dns_status` | real+guide |
| 0536 | DNS Protector | `vpn_dns_status` | real+guide |
| 0537 | Public Wi-Fi Guard | `router_wifi_guide` | guide |
| 0538 | Security Update Checker | `update_status` | real |
| 0539 | Login Alert Watcher | `account_security_guide` | guide |
| 0540 | Failed Login Watcher | `login_events` | real |
| 0541 | Security Log Reader | `login_events` | real |
| 0542 | Website Security Checker | `website_security_check` | real |
| 0543 | SSL Certificate Checker | `website_security_check` | real |
| 0544 | Code Security Scanner | `code_security_scan` | real |
| 0545 | Secret Leak Finder | `code_security_scan` | real |
| 0546 | Dependency Patch Advisor | `code_security_scan` | real |
| 0547 | Security Headers Checker | `website_security_check` | real |
| 0548 | CTF Coach | `security_tutor` | guide |
| 0549 | Security Tutor | `security_tutor` | guide |
| 0550 | Lab Builder | `security_tutor` | guide |
| 0551 | Hash Checker | `download_safety_check` | real |
| 0552 | File Integrity Monitor | `file_integrity_monitor` | real |
| 0553 | USB Guard | `download_safety_check` | real |
| 0554 | Parental Controls Manager | `family_safety_guide` | guide |
| 0555 | Screen Time Manager | `family_safety_guide` | guide |
| 0556 | Safe Search Enforcer | `family_safety_guide` | guide |
| 0557 | Data Exposure Checker | `breach_check` | real/needs-setup |
| 0558 | Digital Footprint Reviewer | `breach_check` | real/needs-setup |
| 0559 | Data Removal Helper | `data_removal_guide` | guide |
| 0560 | Cookie Cleaner | `privacy_cleanup` | guide-confirm |
| 0561 | Tracker Blocker | `privacy_cleanup` | guide-confirm |
| 0562 | Privacy Report Maker | `privacy_cleanup` | guide-confirm |
| 0563 | Identity Theft Helper | `incident_guide` | guide |
| 0564 | Account Recovery Guide | `incident_guide` | guide |
| 0565 | Incident Responder | `incident_guide` | guide |
| 0566 | Evidence Preserver | `incident_guide` | guide |
| 0567 | Cybercrime Reporter | `incident_guide` | guide |
| 0568 | Bank Fraud Responder | `incident_guide` | guide |
| 0569 | SIM Swap Guard | `incident_guide` | guide |
| 0570 | Device Wipe Helper | `incident_guide` | guide |
| 0571 | Security Checklist Runner | `security_posture_check` | real |
| 0572 | Security Score Giver | `security_posture_check` | real |
| 0573 | Threat News Briefer | `threat_intel` | real+guide |
| 0574 | Vulnerability Explainer | `threat_intel` | real+guide |
| 0575 | Smart Home Security Auditor | `router_wifi_guide` | guide |
| 0576 | Camera Feed Protector | `router_wifi_guide` | guide |
| 0577 | Guest Network Setup Helper | `router_wifi_guide` | guide |
| 0578 | Password Rotation Reminder | `account_security_guide` | guide |
| 0579 | Secure Notes Keeper | `file_encryption_helper` | real-confirm/needs-setup |
| 0580 | Secure File Sharer | `file_encryption_helper` | real-confirm/needs-setup |
| 0581 | Message Encryptor | `file_encryption_helper` | real-confirm/needs-setup |
| 0582 | Access Log Keeper | `login_events` | real |
| 0583 | Voice Lock | `access_control` | guide/needs-setup/confirm |
| 0584 | PIN Protector | `access_control` | guide/needs-setup/confirm |
| 0585 | Confirmation Guard | `access_control` | guide/needs-setup/confirm |
| 0586 | Command Audit Trail | `login_events` | real |
| 0587 | Permission Manager | `access_control` | guide/needs-setup/confirm |
| 0588 | Kill Switch | `access_control` | guide/needs-setup/confirm |
| 0589 | Sandbox Runner | `attachment_safety` | real |
| 0590 | Script Explainer | `attachment_safety` | real |
| 0591 | Macro Virus Checker | `download_safety_check` | real |
| 0592 | Screen Lock Timer | `screen_privacy` | real-confirm+guide |
| 0593 | Proximity Lock | `screen_privacy` | real-confirm+guide |
| 0594 | Privacy Screen Mode | `screen_privacy` | real-confirm+guide |
| 0595 | Clipboard Guard | `screen_privacy` | real-confirm+guide |
| 0596 | Social Engineering Coach | `security_tutor` | guide |
| 0597 | Fake Call Recognizer | `phishing_check` | real |
| 0598 | Deepfake Spotter | `phishing_check` | real |
| 0599 | Security Drill Runner | `security_tutor` | guide |
| 0600 | Wi-Fi Password Changer | `router_wifi_guide` | guide |

Summary by primary kind: real 63, guide 37, other 0 (total 100).

## Safety rules
- No offensive capability: no exploitation, fuzzing, credential attacks, or scanning others' systems.
- Risky: defender_scan/file_encryption_helper/privacy_cleanup/access_control/screen_privacy = confirm; secure_delete/firewall_adjust = dangerous (HUD approval, voice yes insufficient).
- Passwords never stored/echoed; breach password check uses HIBP k-anonymity (5-char SHA-1 prefix only); email breach needs HIBP_API_KEY.
- Web checks SSRF-guarded (https, public IPs only, redirect re-check); file tools scoped to SUNDAY_COMPUTER_ROOTS/Documents/Desktop, credential files denied.
- Windows checks use fixed allowlisted argv, shell=False, timeouts; off-Windows returns guide/needs-setup, never fake success.

## Honest gaps
- Voice lock (0583) and PIN (0584): not implemented, needs-setup guidance only.
- Webcam/mic guard (0522/0523): point-in-time permission audit, not a live watcher.
- Threat news (0573): no live feed; CVE lookup via NVD + pointers to CERT-In/CISA KEV.
- Encryption needs `cryptography` package; without it returns needs-setup.
- Live Windows verification pending: Majen to run pytest + HUD hand-test.
