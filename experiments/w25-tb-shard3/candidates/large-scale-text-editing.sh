#!/bin/bash
cat > /app/apply_macros.vim <<'VIM'
call setreg('a', ":s/\\s*,\\s*/,/g\<CR>j")
call setreg('b', "j")
call setreg('c', "l")
:%normal! @a
:%normal! @b
:%normal! @c
:wq
VIM
