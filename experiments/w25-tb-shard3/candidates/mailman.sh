#!/bin/bash
set -e
mkdir -p /etc/mailman3
printf '%s\n' '[mailman]' 'site_owner: admin@local.edu' 'layout: fhs' > /etc/mailman3/mailman.cfg
