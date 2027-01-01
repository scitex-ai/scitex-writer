%% scitex-article.cls -- SciTeX article layout, configured by a layout profile.
%%
%% Shipped with scitex-writer (src/scitex_writer/article/templates/). XeLaTeX
%% with fontspec; Japanese line breaking by XeTeX's ICU breaker, so no
%% xeCJK/luatexja is needed (texlive-xetex alone).
%%
%% `scitex-writer render-article <bundle.json> [--profile NAME]` writes a
%% document for it: the layout PROFILE (YAML; article/profiles/*.yaml, or
%% ~/.scitex/writer/profiles, or <project>/.scitex/writer/profiles) becomes the
%% class options and the \stxarticle... settings below; the BUNDLE becomes the
%% content. See docs/06_SPEC_ARTICLE_BUNDLE.md.
%%
%% Class options: onecolumn|twocolumn, a4paper|b5paper|letterpaper|...,
%% 10pt|11pt|12pt (passed to article).
%%
%% Claims: \stxclaim{<id>}{<printed value>} prints the value and its marker;
%% \stxclaimref{<id>} the marker alone. Both record the claim's position in the
%% .aux with the same \v@claimpos records as Writer's \vclaim, so Writer's
%% emit_claim_anchors.py writes the Live Paper <pdf>.pdf-anchors.json.
\NeedsTeXFormat{LaTeX2e}
\ProvidesClass{scitex-article}[2026/12/17 v1.0 SciTeX article layout]

\RequirePackage{iftex}
\RequireXeTeX
\DeclareOption*{\PassOptionsToClass{\CurrentOption}{article}}
\ProcessOptions\relax
\LoadClass{article}

\RequirePackage{geometry}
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
%% \stxarticlefonts{<serif: body>}{<sans: headings, captions, tables>}. Both
%% are Japanese OpenType families that also carry Latin glyphs (Noto CJK JP,
%% Source Han, IPAex, ...), so one font sets mixed text.
\newcommand\stxarticlefonts[2]{%
  \setmainfont{#1}%
  \setsansfont{#2}%
  \setmonofont{#2}[Scale=0.95]}
\XeTeXlinebreaklocale "ja"
\XeTeXlinebreakskip=0pt plus 0.5pt minus 0.1pt
\XeTeXlinebreakpenalty=0
\linespread{1.12}
\setlength\parindent{1em}
\setlength\parskip{0pt}

%% ---- Profile settings -------------------------------------------------------
\definecolor{stxaccent}{HTML}{000000}
\newcommand\stxarticleaccent[1]{\definecolor{stxaccent}{HTML}{#1}}
\newif\ifstx@numbered \stx@numberedtrue
\newif\ifstx@headrule \stx@headrulefalse
\newif\ifstx@header   \stx@headertrue
\newcommand\stxarticleheadings[2]{% {numbered: true|false}{rule: true|false}
  \csname stx@numbered#1\endcsname\csname stx@headrule#2\endcsname}
\def\stx@headleft{}\def\stx@headright{}\def\stx@foot{\thepage}
%% \stxarticleheader{<left>}{<right>}{<footer>}; \stxarticlenoheader
\newcommand\stxarticleheader[3]{\stx@headertrue
  \def\stx@headleft{#1}\def\stx@headright{#2}\def\stx@foot{#3}}
\newcommand\stxarticlenoheader{\stx@headerfalse}
\def\stx@sourcelabel{出典：}\def\stx@notelabel{注：}
%% \stxarticlelabels{<figure>}{<table>}{<source>}{<note>}
\newcommand\stxarticlelabels[4]{%
  \renewcommand\figurename{#1}\renewcommand\tablename{#2}%
  \def\stx@sourcelabel{#3}\def\stx@notelabel{#4}}
\def\stx@marks{superscript}
\newcommand\stxarticleclaimmarks[1]{\def\stx@marks{#1}}

%% ---- Metadata ---------------------------------------------------------------
\def\stx@category{}\def\stx@title{}\def\stx@subtitle{}\def\stx@authors{}
\newcommand\stxarticlecategory[1]{\def\stx@category{#1}}
\newcommand\stxarticletitle[1]{\def\stx@title{#1}}
\newcommand\stxarticlesubtitle[1]{\def\stx@subtitle{#1}}
\newcommand\stxarticleauthors[1]{\def\stx@authors{#1}}

%% ---- Running header / footer (fixed at \begin{document}) -------------------
\fancypagestyle{plain}{}
\AtBeginDocument{%
  \ifstx@header
    \pagestyle{fancy}\fancyhf{}%
    \fancyhead[L]{\sffamily\footnotesize\color{stxaccent}\stx@headleft}%
    \fancyhead[R]{\sffamily\footnotesize\color{stxaccent}\stx@headright}%
    \fancyfoot[C]{\sffamily\footnotesize\stx@foot}%
    \renewcommand\headrulewidth{0.4pt}\renewcommand\footrulewidth{0pt}%
  \else
    \pagestyle{fancy}\fancyhf{}\fancyfoot[C]{\sffamily\footnotesize\thepage}%
    \renewcommand\headrulewidth{0pt}\renewcommand\footrulewidth{0pt}%
  \fi
  \ifstx@numbered\setcounter{secnumdepth}{1}\else\setcounter{secnumdepth}{0}\fi}

%% ---- Title block (spans both columns in two-column mode) -------------------
\newcommand\stx@titlebody[1]{%
  \begin{minipage}{\textwidth}
    \ifx\stx@category\@empty\else
      {\sffamily\small\bfseries\color{stxaccent}\stx@category\par}\vspace{1.5mm}%
    \fi
    {\sffamily\bfseries\LARGE\raggedright\stx@title\par}%
    \ifx\stx@subtitle\@empty\else
      \vspace{1.5mm}{\sffamily\large\raggedright\stx@subtitle\par}%
    \fi
    \ifx\stx@authors\@empty\else
      \vspace{2.5mm}{\sffamily\small\raggedleft\stx@authors\par}%
    \fi
    \vspace{1.5mm}{\color{stxaccent}\rule{\textwidth}{0.8pt}}\par
    \def\stx@lead{#1}%
    \ifx\stx@lead\@empty\else
      \vspace{2mm}{\small\sffamily #1\par}%
      \vspace{1mm}{\color{stxaccent}\rule{\textwidth}{0.4pt}}\par
    \fi
  \end{minipage}}
%% \stxarticlemaketitle{<lead paragraph, may be empty>}
\newcommand\stxarticlemaketitle[1]{%
  \if@twocolumn
    \twocolumn[{\stx@titlebody{#1}\vspace{5mm}}]%
  \else
    \noindent\stx@titlebody{#1}\par\vspace{5mm}\suppressfloats[t]%
  \fi
  \thispagestyle{fancy}}

%% ---- Sections ----------------------------------------------------------------
\renewcommand\thesection{\arabic{section}}
\titleformat{\section}{\sffamily\bfseries\large\color{stxaccent}}%
  {\thesection.}{0.5em}{}[\ifstx@headrule\vspace{-0.8ex}{\color{stxaccent}\titlerule[0.5pt]}\fi]
\titlespacing*{\section}{0pt}{2.2ex plus .5ex minus .2ex}{1.2ex}
\titleformat{\subsection}{\sffamily\bfseries\normalsize}{}{0pt}{}
\titlespacing*{\subsection}{0pt}{1.6ex plus .4ex}{0.6ex}

%% ---- Floats, captions, 出典 -----------------------------------------------
\captionsetup{font={small,sf},labelfont=bf,labelsep=quad,
  justification=raggedright,singlelinecheck=false}
\captionsetup[table]{position=top,skip=4pt}
\captionsetup[figure]{skip=4pt}
\setlength\dbltextfloatsep{12pt plus 2pt minus 4pt}
\setlength\textfloatsep{10pt plus 2pt minus 4pt}
\newcommand\stxarticlesource[1]{\par\vspace{3pt}%
  {\raggedright\sffamily\footnotesize\stx@sourcelabel#1\par}}
\newcommand\stxarticlenote[1]{\par\vspace{1pt}%
  {\raggedright\sffamily\footnotesize\stx@notelabel#1\par}}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}

%% ---- Claims: per-number citations + PDF positions -------------------------
\def\stx@superscript{superscript}\def\stx@bracket{bracket}
\newcommand\stx@marker[1]{%
  \ifx\stx@marks\stx@superscript
    \textsuperscript{\hyperlink{claim.#1}{\sffamily\color{stxaccent}\detokenize{#1}}}%
  \else\ifx\stx@marks\stx@bracket
    \hyperlink{claim.#1}{{\sffamily\footnotesize\color{stxaccent}[\detokenize{#1}]}}%
  \fi\fi}
\newcommand\stxclaim[2]{%
  \ifvmode\leavevmode\fi
  \global\advance\v@claim@seq\@ne
  \edef\v@claim@n{\the\v@claim@seq}%
  \v@claim@mark{\detokenize{#1}}{\v@claim@n s}%
  #2\stx@marker{#1}%
  \v@claim@mark{\detokenize{#1}}{\v@claim@n e}}
\newcommand\stxclaimref[1]{\stxclaim{#1}{}}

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
%% xeCJK notes the kind of the last letter in two kerns that add up to
%% nothing, and sets the small gap between a Japanese letter and a Latin one by
%% it. A mark between them hid the note and the gap was lost: it is set again
%% behind the mark.
\def\v@claim@letter{\ifhmode\ifdim\lastkern>\z@\ifdim\lastkern<99sp
  \kern-\the\lastkern\kern\the\lastkern\relax\fi\fi\fi}
\def\v@claim@mark#1#2{%
  \edef\v@claim@beside{\v@claim@letter}%
  \ifdefined\v@claim@savepos\if@filesw
    \v@claim@record{#1}{#2}{\the\dimexpr\@totalleftmargin\relax}%
      {\the\linewidth}{\the\ht\strutbox}{\the\dp\strutbox}%
    \ifhmode\ifinner\else
      \vadjust{\v@claim@record{#1}{#2l}{0pt}{0pt}{0pt}{0pt}}%
    \fi\fi
  \fi\fi
  \v@claim@beside}

%% Evidence list: \begin{stxarticleclaims}{根拠一覧} \stxarticleclaim{id}{text} ...
\newenvironment{stxarticleclaims}[1]{%
  \section*{#1}%
  \footnotesize\sffamily\raggedright
  \begin{description}[font=\normalfont\bfseries\color{stxaccent},
    leftmargin=2.8em,labelwidth=2.4em,labelsep=0.4em,itemsep=1pt,parsep=0pt]}
  {\end{description}}
\newcommand\stxarticleclaim[2]{\item[\hypertarget{claim.#1}{\detokenize{#1}}]#2}

\endinput
