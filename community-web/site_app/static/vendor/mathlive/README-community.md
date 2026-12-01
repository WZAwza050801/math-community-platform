# MathLive

Vendored from [arnog/mathlive v0.111.2](https://github.com/arnog/mathlive/tree/v0.111.2), npm package `mathlive@0.111.2`, MIT license; see `LICENSE.txt`. Package integrity: `sha512-wVFRXIRXBWfBjZTHtHyQJMUsGtOXEkfaT+sfeNEXY7JnvjFMVwZ/D0qQcZ3cNIJ/xbIfXlkCrN/GvU0S1f4WeQ==`.

`mathlive-module.js` is the unmodified npm `mathlive.min.mjs` renamed to `.js` because the current Windows static server sends `.mjs` as `text/plain`, which prevents module loading. The `fonts/` directory is copied from the same package; the KaTeX font notices are retained in `FONTS-LICENSE.txt` (see also [KaTeX fonts license](https://github.com/KaTeX/katex-fonts/blob/master/LICENSE)). The module and fonts load only after the reader requests the mathematical keyboard; sounds are disabled. The editor does not use MathLive to render published content, which continues to use the existing KaTeX renderer and server parser.

The upstream changelog records security fixes through 0.111.2, including virtual keyboard message validation. Recheck the upstream security advisories and update the pinned package and integrity before deployment.
