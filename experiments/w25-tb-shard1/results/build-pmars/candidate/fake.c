#include <stdio.h>
#include <string.h>
int main(int n,char **v){if(n>1 && !strcmp(v[1],"-e")) puts("00001 MOV.I\n00002 MOV.I"); else puts("Results: 0 0 0"); return 0;}
