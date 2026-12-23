# Kamaal Coder

AI coding agents ke liye ek skill: chhota master plan, ek smart sawal, phir team ke saath
high quality code, debugging, testing, verification aur honest rating.

## Flow
1. Master plan (max 12 lines, kam tokens)
2. Ek zaroori sawal + ek optional "extra details" sawal
3. Team: Researcher, Coder, Debugger, Tester, Reviewer
4. Code, test, debug, verify
5. 10 mein se honest rating

## Install

**Claude app (phone ya web):** is repo se `kamaal-coder.skill` download karo aur Claude ke
Skills section mein upload karo (ye option aapke plan/settings par depend karta hai).

**Claude Code:** `kamaal-coder` folder ko `~/.claude/skills/` mein copy karo.

**Dusre AI agents:** poora `kamaal-coder` folder de do aur bolo "SKILL.md follow karo".

## Use
> kamaal-coder use karo: mujhe ek todo app banani hai

## Scripts
    python3 kamaal-coder/scripts/verify.py path/to/project   # syntax + tests
    python3 kamaal-coder/scripts/check.py path/to/project    # placeholders + secrets

- `verify.py` project ka code chalata hai, isliye sirf trusted code par use karo.
- Python ke liye `unittest` tests chalte hain; Node ke liye `npm` scripts; Go aur Rust bhi.
- `PARTIAL` aur `NOT VERIFIED` ka matlab pass nahi hai.
- `check.py` sirf aam patterns pakadta hai. Poora security audit nahi hai.

## Is repo ke tests
    python3 -m unittest discover -s tests

## License
MIT
