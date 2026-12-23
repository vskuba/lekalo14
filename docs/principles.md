# Principles — what the package promises

> Every file of a project has one declared pattern, every pattern has a checked structure, and every link between patterns is checked from both ends.

1. **Registry.** The patterns are the files of one folder; a file without a pattern is an error.
2. **Structure and lint.** A pattern describes the structure of its files and carries the rules that check it.
3. **Links are checked.** Rules cover the links between patterns as far as a machine can decide them.
4. **A change pulls its neighbours.** Changing a file names the files of linked patterns to check again.
5. **Exactly one pattern per file.** Two matching patterns are an error, like none.
6. **A link is data.** It is declared in the pattern, not hidden in the code of a rule.
7. **A link has two ends.** A reference to nothing is an error; so is a file that must be referenced and is not.
8. **Exact answers only.** No scores, network, clock or randomness: one tree, one answer.
9. **A check is proven.** The package proves every line by itself: it must accept a line made from it and fail without one; a line or a link that meets no file is an error; a function carries a text it must catch.
10. **An error says what to do.** File, line, what was expected and how to fix it; never the content of the file.
11. **A description moves only towards stricter.** A check that existed and is gone is an error until a person permits it; exceptions, ignored files and old debt stand in one folder with their reasons.
12. **Old debt only shrinks.** Known findings are recorded when a project joins; new ones fail, and a paid one must leave the record.
13. **A pattern is a few lines.** The reason and the declaration stand together and can be read aloud; there is nothing beside them to disagree with.
14. **The package obeys itself.** Its own files have patterns and its own tests call the same function.
