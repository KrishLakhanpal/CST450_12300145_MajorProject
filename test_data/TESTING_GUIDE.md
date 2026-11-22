# Testing guide

Sample data and step by step checks for every feature of the portal. Open http://127.0.0.1:5000.
Files referred to below are in this `test_data` folder.

## 1. Existing accounts

| Role | Email | Password |
| --- | --- | --- |
| Admin | admin@davuniversity.in | admin123 |
| Admin | placement@davuniversity.in | Admin@123 |
| Student | student@davuniversity.in | Student@123 |
| Student (demo) | aman@davuniversity.in | student123 |

## 2. Students to register

Register each one at **Register**. All values below pass validation.

| Field | Student 1 | Student 2 | Student 3 | Student 4 | Student 5 |
| --- | --- | --- | --- | --- | --- |
| Full name | Rahul Verma | Ananya Singh | Mohit Bansal | Kavya Nair | Arjun Mehra |
| Roll number | 12300201 | 12300202 | 12300203 | 12300204 | 12300205 |
| Email | rahul.verma@davuniversity.in | ananya.singh@davuniversity.in | mohit.bansal@davuniversity.in | kavya.nair@davuniversity.in | arjun.mehra@davuniversity.in |
| Mobile | 9876501201 | 9876501202 | 9876501203 | 9876501204 | 9876501205 |
| Programme | B.Tech | B.Tech | MBA | MCA | B.Tech |
| Department | Computer Science & Engineering | Electronics & Communication | Management | Computer Applications | Mechanical Engineering |
| Branch | CSE | ECE | Management | IT | ME |
| Section (type it) | A | B | C | D | A |
| Batch | 2027 | 2027 | 2026 | 2026 | 2027 |
| CGPA | 8.7 | 7.4 | 6.8 | 5.9 | 7.9 |
| Active backlogs | 0 | 0 | 0 | 1 | 2 |
| Password | Rahul@2026 | Ananya@2026 | Mohit@2026 | Kavya@2026 | Arjun@2026 |
| Resume to upload | resumes/rahul_verma_resume.docx | resumes/ananya_singh_resume.pdf | resumes/mohit_bansal_resume.txt | resumes/kavya_nair_resume.docx | resumes/arjun_mehra_resume.pdf |

Optional profile values (My Profile): 10th percentage `91.4`, 12th percentage `88`,
LinkedIn `https://www.linkedin.com/in/rahul-verma`, GitHub `https://github.com/rahulverma`,
photo `photos/profile_photo.png`.

**Expected eligibility for the drives already in the portal:**

| Student | Eligible for | Why the others are not shown as eligible |
| --- | --- | --- |
| Rahul | Infosys, Amazon, Quark | - |
| Ananya | Infosys, Quark | Amazon needs CSE/IT and CGPA 8 |
| Mohit | Infosys | Amazon and Quark are for engineering branches |
| Kavya | none | CGPA 5.9 and 1 backlog are below every drive's limit |
| Arjun | none | 2 backlogs; open drives allow 0 |

## 3. Drives to post (log in as admin)

Go to **Drives > Post new drive**.

| Field | Drive A | Drive B | Drive C |
| --- | --- | --- | --- |
| Company | Google | Deloitte | Larsen & Toubro |
| Job role | Software Engineering Intern | Business Analyst | Graduate Engineer Trainee |
| Job type | Internship + PPO | Full-time | Full-time |
| Package (LPA) | 25 | 7.5 | 5.5 |
| Location | Bengaluru | Gurugram | Mumbai |
| Minimum CGPA | 8.5 | 6.5 | 6 |
| Maximum backlogs | 0 | 0 | 2 |
| Programmes | B.Tech | MBA, BBA | B.Tech |
| Branches | CSE, CSE (AI & ML), IT | (none ticked) | ME, CE, EE |
| Skills | python, data structures, algorithms, system design, git | excel, sql, communication, analytics, presentation | autocad, solidworks, manufacturing, quality control |
| Deadline | 08-12-2026 | 10-12-2026 | 12-12-2026 |
| Drive date | 15-12-2026 | 17-12-2026 | 19-12-2026 |
| **Students notified** | **3** (Rahul, Aman, Priya) | **1** (Mohit) | **2** (Arjun, Karan) |

After posting Deloitte, add two application questions on the page that opens:

| Label | Answer type | Required |
| --- | --- | --- |
| Willing to relocate to Gurugram? | Yes / No | ticked |
| Expected joining date | Date | not ticked |

## 4. Feature checklist

| # | Do this | Expected result |
| --- | --- | --- |
| 1 | Log in as Rahul, open the bell icon | "New drive: Google"; clicking it opens the drive |
| 2 | Rahul applies to Google | "Resume match: 100%"; status Applied |
| 3 | Ananya applies to Quark | "Resume match: 60%" |
| 4 | Mohit opens Deloitte and clicks Apply without answering | Error next to "Willing to relocate to Gurugram?" |
| 5 | Mohit answers Yes and applies | Applied; admin sees the answer under Applicants > Answers and in the CSV |
| 6 | Kavya opens Drives > Eligible for me | Empty list; each drive page shows which rule fails |
| 7 | Rahul withdraws the Google application, then applies again | Withdraw works only while the status is Applied |
| 8 | Admin: Drives > Infosys > Apply for students, Minimum CGPA 7, Apply filters | Rahul and Ananya are listed (Mohit 6.8, Kavya and Arjun not eligible) |
| 9 | Tick Select all, click Apply for selected | Both get applications and a notification "Applied to Infosys" |
| 10 | Admin moves Rahul's Google application to Shortlisted | Rahul gets "Google: Shortlisted" in notifications |
| 11 | Admin: Students, type `A` in the Section filter | Rahul and Arjun, among others |
| 12 | Admin: Export CSV on any drive | File includes department, section, profile fields and question answers |
| 13 | Admin: Settings > Branches, add `Biotechnology` | It appears in the register form immediately |
| 14 | Settings > Stages, add `Aptitude test`, type In progress, Kiosk ticked | Shows as a tab on applicants pages |
| 15 | Settings > Profile fields, add `Gap years`, Number, Required | Students must fill it before applying |
| 16 | Settings > General, set Student email domain `davuniversity.in` | Registering with a gmail.com address is refused |
| 17 | Login page > Forgot password? with rahul.verma@davuniversity.in | Without email set up, the reset link is printed in the server console; open it and set `Rahulnew@2026` |
| 18 | Admin: Students > Kavya > Set a new password `Kavya@2027` | Kavya can log in with it and gets a notification |
| 19 | Contact form on the home page | Message appears in Admin > Enquiries with an unread count |
| 20 | Settings > Team, add `Neha Kapoor`, `neha.kapoor@davuniversity.in`, `Neha@2026` | She can log in as an admin |

## 5. Validation checks (each should be refused with a message next to the field)

**Register**

| Field | Try | Message |
| --- | --- | --- |
| Full name | `A` / `Rahul123` / `<b>x</b>` | at least 2 characters / letters only |
| Roll number | `12` / `123 45` / `12300201` (again) | at least 3 characters / allowed characters / already registered |
| Email | `rahul@` / `rahul@gmail` / `rahul..v@test.com` / an existing email | valid email / already exists |
| Mobile | `12345` / `5876543210` / `98765432101` | valid 10 digit number |
| CGPA | `11` / `-1` / `abc` | between 0 and 10 |
| Backlogs | `1.5` / `-2` | whole number between 0 and 50 |
| Programme, Department, Branch, Batch | leave on Select | required |
| Section | leave empty / `A@` / `-A` | required / letters, numbers, spaces and hyphens only |
| Password | `short1A` / `alllowercase1` / `NOLOWER123` / `NoDigitsHere` | 8+ chars with upper, lower and number |
| Confirm password | different from password | Passwords do not match |

**Login / forgot / reset / change password**

| Try | Message |
| --- | --- |
| Login with empty fields | Email and Password are required |
| Login with a wrong password | Invalid email or password |
| Forgot password with `abc` | valid email |
| Change password with a wrong current password | Current password is incorrect |
| New password the same as the current one | must be different |

**My Profile**

| Field | Try |
| --- | --- |
| LinkedIn | `https://facebook.com/me` or `linkedin.com/in/x` (no https) |
| GitHub | `ftp://github.com/x` |
| About you | more than 1000 characters |
| 10th percentage | `ninety` |
| Photo | `invalid_files/fake_photo.png` (not a real image), `invalid_files/large_photo.png` (over 2 MB) |

**Resume upload**

| File | Result |
| --- | --- |
| `invalid_files/program.exe` | must be a DOCX, PDF or TXT file |
| `invalid_files/fake_resume.pdf` | does not look like a real PDF file |
| `invalid_files/empty_resume.txt` | file is empty |
| `invalid_files/too_large_resume.pdf` | "file is too large" page (over 5 MB) |

**Post / edit drive**

| Field | Try |
| --- | --- |
| Company | `G` (too short) |
| Package | `0` or `600` |
| Minimum CGPA | `12` |
| Maximum backlogs | `1.5` |
| Deadline | yesterday's date, or a date after the drive date |
| Skills | the same skill twice is merged; more than 30 skills is refused |
| Description | more than 5000 characters |

**Settings**

| Form | Try |
| --- | --- |
| General | empty Institution name, Short name `TOOLONGNAME`, Contact email `bad`, Contact phone `call me`, Email domain `not a domain`, Season `next year` |
| Programmes | `b.tech` (already exists, any case) |
| Batches | `Final year` (must be `2026` or `2022-2026`) |
| Stages | name `applied` (exists), name `X` (too short) |
| Profile fields | label `X`, a Dropdown with only one option |
| Team | name `Agent 007`, email `x@test`, password `weak`, confirmation not matching |
| Admin profile | Phone `phone` |

**Contact form (home page)**

| Try | Message |
| --- | --- |
| Name `HR`, Message `Hi` | Message must be at least 10 characters |
| Organisation longer than 150 characters | too long |

To start over with only demo data, stop the server, delete `instance/placement.db`, then run
`flask --app run seed` and start the server again.
