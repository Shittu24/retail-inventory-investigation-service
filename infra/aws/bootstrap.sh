#!/bin/bash
set -euo pipefail

# A backstop, not a replacement for Terraform destroy. The EC2 shutdown policy
# is terminate, and the root volume is configured to be deleted with it.
shutdown -h +120
dnf install -y docker python3
systemctl enable --now docker
mkdir -p /usr/local/lib/docker/cli-plugins /opt/retail-demo

cd /tmp
base=https://github.com/docker/compose/releases/download/v2.39.4
curl --fail --location --retry 3 "$base/docker-compose-linux-x86_64" -o docker-compose-linux-x86_64
curl --fail --location --retry 3 "$base/checksums.txt" -o compose-checksums.txt
grep 'docker-compose-linux-x86_64$' compose-checksums.txt | sha256sum --check -
install -m 755 docker-compose-linux-x86_64 /usr/local/lib/docker/cli-plugins/docker-compose
touch /opt/retail-demo/bootstrap-complete
