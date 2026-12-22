<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-dark.png">
    <img src="logo.png" alt="zdatobot robot logo" width="120">
  </picture>
</p>

# zdatobot

Sometime this year I realized that a lot of what I want to read in my spare time is longform articles from the World Wide Web, but that reading them on a phone or even a laptop is, for me, often a way to feel overwhelmed and attention-scattered. I want to be intentional about what I read and not click from page to page while being advertised to. I want to use my smartphone only occasionally as a utility. I want to visit the Internet but not live there.

So I wrote this small python tool that takes websites, .txt, or .html files and formats them into little booklets for reading later. What it wastes in paper it saves in my attention and frankly I'll take the tradeoff. I'm making it public in case anyone else likes it or could use it. I haven't tested it on Windows; if you do, let me know how it goes. 

Zdatobot comes from a combination of samizdat and robot. It's designed by me, co-coded with Claude (the computer is better at computer; oh well). Have a nice time on the Internet!




## Set up on Mac (see below for setup on Windows, which I haven't tested)

You don't need to have Python already. The conda route installs it for you.

1. If you don't have conda, install Miniforge (a free version of conda) from
   https://conda-forge.org/download/, then open a new Terminal window.
2. In Terminal, go to the zdatobot folder (type `cd `, drag the folder onto the window, press Enter).
3. Set up (once):

       conda env create -f environment.yml
       conda activate zdatobot

Run `conda activate zdatobot` in each new terminal before using the script.

Without conda: `pip install -r requirements.txt` (Python 3.10 or newer). WeasyPrint also needs the Pango library; on a Mac run `brew install pango` first. If that doesn't work, see
https://doc.courtbouillon.org/weasyprint/stable/first_steps.html


## Use


From inside the `zdatobot` folder, run `conda activate zdatobot`. Put the articles you want to read (.html or .txt) in the `input` folder, then:

    python zdatobot.py                   # lists the files in ./input and asks which one
    python zdatobot.py saved-page.html   # a file in ./input
    python zdatobot.py https://example.org/some-article

Some sites (paywalled, or built with JavaScript) can't be downloaded by URL. Save the page as .html from your browser into `input` and use the file instead.

The script reads the article, then shows you the title, author, font sizes and filename:

    Article:
    title         Reading Lolita in the Barracks
    author        Sheon Han
    Paper: A4
    Font sizes:
      title         62.6 pt  (auto: the biggest that fits the cover)
      author        20 pt
      raw text      9.5 pt
    The PDF will be saved as:
      pdfs/20261203_Reading_Lolita_in_the_Barracks.pdf

Then it asks whether to change anything:

- `et` edit the title (the filename follows it, unless you've chosen your own)
- `ea` edit the author (`-` removes it)
- `t` title size (the title can't be made bigger than fits on the cover)
- `a` author size
- `r` raw text size (the article text)
- `f` filename (always saved inside ./pdfs)
- Enter: make the PDF

Add `-y` to skip the questions and use the defaults.

The PDF goes in the `pdfs` folder. The name is the date, then the title with underscores: `YYYYMMDD_Title_With_Underscores.pdf`.

Add `--letter` to make the booklet for US Letter paper instead of A4, for example `python zdatobot.py saved-page.html --letter`. The default filename then ends in `_letter`.

## Printing

The PDF is A4 landscape sheets with two A5 pages on each (unless `--letter` has been selected; see above), already in booklet order. Print on the matching paper size, double-sided, **flip on short edge**, then stack the sheets and fold them in half. The back cover (logo) ends up on the outside back. Booklets are padded to a multiple of 4 pages, so short articles may have a few blank pages before the back cover.

## What it does to the article

- Keeps the article text, headings, quotes, lists and code. Drops menus, adverts, comments and images.
- Links become plain text (the URLs are not printed).
- A short bold-only line is treated as a heading. A line of dashes ("------") becomes a centred `* * *` scene break.
- For .txt files, the first short paragraph is the title and a "By ..." line is the author. Lines wrapped by hand are joined into paragraphs, and "- item" lines become lists.
- PDF and EPUB input are not supported yet.

## Files

- `zdatobot.py` the script
- `input/` your articles go here (it holds "Reading Lolita in the Barracks" from Asterisk as an example)
- `pdfs/` the finished booklets land here (it holds the example booklet)
- `logo.png` the back-cover logo (delete it and the back cover just has the text)
- `fonts/` Jost, which is free under the SIL Open Font License (`fonts/OFL.txt`)
- `environment.yml` conda environment (Python and the packages below)
- `requirements.txt` Python packages, for pip

Page size, margins and the default sizes are the constants and CSS near the top of `zdatobot.py`.



_________________

## Set up on Windows (beta)

These steps haven't been tested on a Windows computer yet. If you're someone who's trying to run this on Windows and something fails, tell me at [tjarnik] [at] [gmail]

1. Install Miniforge (a free version of conda) from https://conda-forge.org/download/ with the default options.
2. Get zdatobot: on https://github.com/tjarnikova/zdatobot press **Code**, then **Download ZIP**. Right-click the file and choose **Extract All**.
3. Open **Miniforge Prompt** from the Start menu (not PowerShell or the ordinary Command Prompt).
4. Go to the folder that contains `zdatobot.py`. For example, if you extracted it in Downloads:

        cd %USERPROFILE%\Downloads\zdatobot-main\zdatobot-main

   Type `dir` to check. You should see `zdatobot.py` and `environment.yml`. If you only see another folder, `cd` into it.
5. Set up (once; it can take a few minutes):

        conda env create -f environment.yml
        conda activate zdatobot

6. Try it on an article in the `input` folder (make the folder if it isn't there):

        python zdatobot.py

Next time, open Miniforge Prompt, `cd` to the folder, run `conda activate zdatobot`, then run the script.

Windows notes:

- When you choose your own filename, don't use `\ / : * ? " < > |`.
- Save .txt articles with UTF-8 encoding, or accented letters and curly quotes may come out wrong.

### If you see "cannot load library"

This means WeasyPrint can't find Pango. The other route is to install it with MSYS2:

1. Install Python 3.10 or newer from https://www.python.org/downloads/windows/
2. Install MSYS2 from https://www.msys2.org with the default options.
3. In the **MSYS2 UCRT64** window, run `pacman -S mingw-w64-ucrt-x86_64-pango`, then close it.
4. Open **Command Prompt**, `cd` to the zdatobot folder and run:

        py -m venv venv
        venv\Scripts\activate.bat
        pip install -r requirements.txt
        set WEASYPRINT_DLL_DIRECTORIES=C:\msys64\ucrt64\bin
        python zdatobot.py

   In each new window, run the `activate.bat` and `set` lines again before the script.