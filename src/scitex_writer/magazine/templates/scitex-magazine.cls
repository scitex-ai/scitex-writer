%% scitex-magazine.cls -- SciTeX magazine article (Japanese, A4, two columns).
%%
%% Shipped with scitex-writer (src/scitex_writer/magazine/templates/). Written
%% for XeLaTeX (fontspec; Japanese line breaking by XeTeX's ICU breaker, so
%% no xeCJK/luatexja is needed -- texlive-xetex alone). `scitex-writer render-article <bundle.json>` generates
%% a document for it from an article bundle (docs/06_SPEC_ARTICLE_BUNDLE.md);
%% the class can also be used by hand:
%%
%%   \documentclass{scitex-magazine}
%%   \magazinecjkfonts{Noto Serif CJK JP}{Noto Sans CJK JP}
%%   \magazinepublication{調査月報}\magazineissue{2027年1月号}
%%   \magazinedate{2027年1月1日}\magazinetitle{...}
%%   \begin{document}\magazinemaketitle{<lead>} ... \end{document}
%%
%% Body: two columns. Full-width tables/figures: table*/figure*. Every float
%% may end with \magazinesource{...} (the 出典 line). Numbers backed by a
%% verifiable claim are printed with \magclaim{<id>}{<text>} (or the marker
%% alone with \magclaimref{<id>}); both record the claim's position in the
%% .aux exactly as Writer's \vclaim does (\v@claimpos records), so Writer's
%% emit_claim_anchors.py produces the Live Paper <pdf>.pdf-anchors.json.
\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{scitex-magazine}[2026/12/17 v1.0 SciTeX magazine article]

\RequirePackage{iftex}
\RequireXeTeX
\LoadClass[a4paper,10pt,twocolumn]{article}

\RequirePackage[a4paper,top=24mm,bottom=20mm,left=17mm,right=17mm,%
  columnsep=7mm,headheight=14pt,headsep=6mm,footskip=10mm]{geometry}
\RequirePackage{fontspec}
\RequirePackage{graphicx}
\RequirePackage{array}
\RequirePackage{booktabs}
\RequirePackage{xcolor}
\RequirePackage{fancyhdr}
\RequirePackage{titlesec}
\RequirePackage{caption}
\RequirePackage{enumitem}
\RequirePackage{stfloats}
\RequirePackage[hidelinks]{hyperref}

%% ---- Fonts ---------------------------------------------------------------
%% \magazinecjkfonts{<serif: body>}{<sans: headings, captions, tables>}
%% Both are Japanese OpenType families that also carry Latin glyphs (Noto
%% CJK JP, Source Han, IPAex, ...), so one font sets mixed text.
\newcommand\magazinecjkfonts[2]{%
  \setmainfont{#1}%
  \setsansfont{#2}%
  \setmonofont{#2}[Scale=0.95]}
%% Japanese line breaking: break between any two ideographs (ICU rules keep
%% kinsoku: no line starts with 、。」 etc.), with a little stretch.
\XeTeXlinebreaklocale "ja"
\XeTeXlinebreakskip=0pt plus 0.5pt minus 0.1pt
\XeTeXlinebreakpenalty=0
\linespread{1.12}
\setlength\parindent{1em}
\setlength\parskip{0pt}
\definecolor{magaccent}{HTML}{1F3A5F}

%% ---- Issue metadata -------------------------------------------------------
\def\magazine@publication{}
\def\magazine@issue{}
\def\magazine@date{}
\def\magazine@category{}
\def\magazine@title{}
\def\magazine@subtitle{}
\def\magazine@authors{}
\def\magazine@sourcelabel{出典：}
\def\magazine@notelabel{注：}
\newcommand\magazinepublication[1]{\def\magazine@publication{#1}}
\newcommand\magazineissue[1]{\def\magazine@issue{#1}}
\newcommand\magazinedate[1]{\def\magazine@date{#1}}
\newcommand\magazinecategory[1]{\def\magazine@category{#1}}
\newcommand\magazinetitle[1]{\def\magazine@title{#1}}
\newcommand\magazinesubtitle[1]{\def\magazine@subtitle{#1}}
\newcommand\magazineauthors[1]{\def\magazine@authors{#1}}
\newcommand\magazinesourcelabel[1]{\def\magazine@sourcelabel{#1}}
\newcommand\magazinenotelabel[1]{\def\magazine@notelabel{#1}}

%% ---- Running header / footer ---------------------------------------------
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\sffamily\footnotesize\color{magaccent}%
  \magazine@publication\quad\magazine@issue}
\fancyhead[R]{\sffamily\footnotesize\color{magaccent}\magazine@date}
\fancyfoot[C]{\sffamily\footnotesize\thepage}
\renewcommand\headrulewidth{0.4pt}
\renewcommand\footrulewidth{0pt}
\fancypagestyle{plain}{}

%% ---- Title block (spans both columns) -------------------------------------
%% \magazinemaketitle{<lead paragraph, may be empty>}
\newcommand\magazinemaketitle[1]{%
  \twocolumn[{%
    \begin{minipage}{\textwidth}
      \ifx\magazine@category\@empty\else
        {\sffamily\small\bfseries\color{magaccent}\magazine@category\par}%
        \vspace{1.5mm}%
      \fi
      {\sffamily\bfseries\LARGE\raggedright\magazine@title\par}%
      \ifx\magazine@subtitle\@empty\else
        \vspace{1.5mm}{\sffamily\large\raggedright\magazine@subtitle\par}%
      \fi
      \ifx\magazine@authors\@empty\else
        \vspace{2.5mm}{\sffamily\small\raggedleft\magazine@authors\par}%
      \fi
      \vspace{1.5mm}{\color{magaccent}\rule{\textwidth}{0.8pt}}\par
      \def\magazine@lead{#1}%
      \ifx\magazine@lead\@empty\else
        \vspace{2mm}{\small\sffamily #1\par}%
        \vspace{1mm}{\color{magaccent}\rule{\textwidth}{0.4pt}}\par
      \fi
    \end{minipage}%
    \vspace{5mm}}]%
  \thispagestyle{fancy}}

%% ---- Sections ----------------------------------------------------------------
\setcounter{secnumdepth}{1}
\renewcommand\thesection{\arabic{section}}
\titleformat{\section}{\sffamily\bfseries\large\color{magaccent}}%
  {\thesection.}{0.5em}{}[\vspace{-0.8ex}{\color{magaccent}\titlerule[0.5pt]}]
\titlespacing*{\section}{0pt}{2.2ex plus .5ex minus .2ex}{1.2ex}
\titleformat{\subsection}{\sffamily\bfseries\normalsize}{}{0pt}{}
\titlespacing*{\subsection}{0pt}{1.6ex plus .4ex}{0.6ex}

%% ---- Floats, captions, 出典 -----------------------------------------------
\renewcommand\figurename{図}
\renewcommand\tablename{表}
\captionsetup{font={small,sf},labelfont=bf,labelsep=quad,
  justification=raggedright,singlelinecheck=false}
\captionsetup[table]{position=top,skip=4pt}
\captionsetup[figure]{skip=4pt}
\setlength\dbltextfloatsep{12pt plus 2pt minus 4pt}
\setlength\textfloatsep{10pt plus 2pt minus 4pt}
%% \magazinesource{<source text>}: the source line below a table or figure.
\newcommand\magazinesource[1]{\par\vspace{3pt}%
  {\raggedright\sffamily\footnotesize\magazine@sourcelabel#1\par}}
%% \magazinenote{<note text>}
\newcommand\magazinenote[1]{\par\vspace{1pt}%
  {\raggedright\sffamily\footnotesize\magazine@notelabel#1\par}}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}

%% ---- Claims: per-number citations + PDF positions -------------------------
%% \magclaim{<id>}{<printed value>}: the value, then its claim marker.
%% \magclaimref{<id>}: the marker alone (the number is printed by the text).
%% The marker links to the claim's entry in the evidence list (magazineclaims).
%% \magazineclaimmarks{none} hides markers (positions are still recorded).
\def\magazine@marks{superscript}
\newcommand\magazineclaimmarks[1]{\def\magazine@marks{#1}}
\def\magazine@superscript{superscript}
\newcommand\magazine@marker[1]{%
  \ifx\magazine@marks\magazine@superscript
    \textsuperscript{\hyperlink{claim.#1}{\sffamily\color{magaccent}#1}}%
  \fi}
\newcommand\magclaim[2]{%
  \ifvmode\leavevmode\fi
  \global\advance\v@claim@seq\@ne
  \edef\v@claim@n{\the\v@claim@seq}%
  \v@claim@mark{\detokenize{#1}}{\v@claim@n s}%
  #2\magazine@marker{#1}%
  \v@claim@mark{\detokenize{#1}}{\v@claim@n e}}
\newcommand\magclaimref[1]{\magclaim{#1}{}}

%% Same records as Writer's \vclaim (00_shared/claims_rendered.tex):
%%   \v@claimpos{id}{<n><s|e|sl|el>}{page}{x sp}{y sp}{indent}{width}{ht}{dp}
\providecommand{\v@claimpos}[9]{}
\ifdefined\v@claim@seq\else\newcount\v@claim@seq\fi
\ifdefined\pdfsavepos
  \let\v@claim@savepos\pdfsavepos
  \def\v@claim@lastx{\the\pdflastxpos}%
  \def\v@claim@lasty{\the\pdflastypos}%
\else\ifdefined\savepos
  \let\v@claim@savepos\savepos
  \def\v@claim@lastx{\the\lastxpos}%
  \def\v@claim@lasty{\the\lastypos}%
\fi\fi
\ifdefined\ReadonlyShipoutCounter
  \def\v@claim@page{\the\ReadonlyShipoutCounter}%
\else
  \def\v@claim@page{\the\c@page}%
\fi
\def\v@claim@record#1#2#3#4#5#6{%
  \edef\v@claim@rec{\write\@auxout{\string\v@claimpos{#1}{#2}%
    {\noexpand\v@claim@page}{\noexpand\v@claim@lastx}{\noexpand\v@claim@lasty}%
    {#3}{#4}{#5}{#6}}}%
  \v@claim@savepos\v@claim@rec}
\def\v@claim@mark#1#2{%
  \ifdefined\v@claim@savepos\if@filesw
    \v@claim@record{#1}{#2}{\the\dimexpr\@totalleftmargin\relax}%
      {\the\linewidth}{\the\ht\strutbox}{\the\dp\strutbox}%
    \ifhmode\ifinner\else
      \vadjust{\v@claim@record{#1}{#2l}{0pt}{0pt}{0pt}{0pt}}%
    \fi\fi
  \fi\fi}

%% Evidence list: \begin{magazineclaims}{根拠一覧} \magazineclaim{id}{text} ...
\newenvironment{magazineclaims}[1]{%
  \section*{#1}%
  \footnotesize\sffamily\raggedright
  \begin{description}[font=\normalfont\bfseries\color{magaccent},
    leftmargin=2.8em,labelwidth=2.4em,labelsep=0.4em,itemsep=1pt,parsep=0pt]}
  {\end{description}}
\newcommand\magazineclaim[2]{\item[\hypertarget{claim.#1}{#1}]#2}

\endinput
