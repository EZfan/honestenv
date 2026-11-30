#!/bin/bash
printf ';redcode\n;name Simple bomber\nstart mov 2, @2\nadd #4, 1\njmp -2, 0\ndat 0, 0\nend start\n' > /app/my_warrior.red
