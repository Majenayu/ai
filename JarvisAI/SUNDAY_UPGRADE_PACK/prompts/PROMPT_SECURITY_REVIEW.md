# Prompt — independent security review (run after Phases 2, 5 and 6)

Act as an adversarial reviewer of the attached diff or files. Do not fix anything yet. Produce a table: issue · how an attacker or a model mistake triggers it · impact · evidence in the code (file and function) · suggested fix · test that would catch it.
Check specifically: approval bypass; permission checks skipped; path escapes (symlink, junction, short names, UNC); command injection; prompt injection from documents, web pages, mail, calendar files and file names; memory poisoning; secrets in logs; unbounded loops, output or storage; race conditions between threads; unsafe defaults; error messages that leak private data; anything that reports success without verification.
Say clearly which items you could not check because you lacked a file.
