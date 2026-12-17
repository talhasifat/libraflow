#!/usr/bin/env bash
# Install only the AWS CLI Session Manager plugin. No credentials or service restarts.
set -euo pipefail
umask 077
[[ $EUID -eq 0 && $(hostname -s) == libraflow-dev && $(dpkg --print-architecture) == amd64 ]]
version=1.2.896.0
sha=53f51fcc67314a4bf85888a38a3967cd41f8d0f28a60a9469a63acf935ba713e
pkg=session-manager-plugin
url="https://s3.amazonaws.com/session-manager-downloads/plugin/$version/ubuntu_64bit/$pkg.deb"
installed=$(dpkg-query -W -f='${Status} ${Version}' "$pkg" 2>/dev/null || true)
if [[ -z $installed ]]; then
  for path in /usr/local/bin/$pkg /usr/bin/$pkg /usr/local/sessionmanagerplugin/bin/$pkg; do
    [[ ! -e $path && ! -L $path ]] || { echo 'Refusing unmanaged plugin replacement' >&2; exit 1; }
  done
  stage=$(mktemp -d)
  trap 'rm -rf -- "$stage"' EXIT
  for suffix in '' .sig; do
    curl --proto '=https' --fail --silent --show-error --max-time 120 --retry 2 "$url$suffix" -o "$stage/plugin.deb$suffix"
  done
  echo "$sha  $stage/plugin.deb" | sha256sum --check
  # AWS public signer from https://docs.aws.amazon.com/systems-manager/latest/userguide/install-plugin-linux-verify-signature.html
  gpg --homedir "$stage" --batch --dearmor -o "$stage/aws.gpg" <<'KEY'
-----BEGIN PGP PUBLIC KEY BLOCK-----

mFIEZ5ERQxMIKoZIzj0DAQcCAwQjuZy+IjFoYg57sLTGhF3aZLBaGpzB+gY6j7Ix
P7NqbpXyjVj8a+dy79gSd64OEaMxUb7vw/jug+CfRXwVGRMNtIBBV1MgU1NNIFNl
c3Npb24gTWFuYWdlciA8c2Vzc2lvbi1tYW5hZ2VyLXBsdWdpbi1zaWduZXJAYW1h
em9uLmNvbT4gKEFXUyBTeXN0ZW1zIE1hbmFnZXIgU2Vzc2lvbiBNYW5hZ2VyIFBs
dWdpbiBMaW51eCBTaWduZXIgS2V5KYkBAAQQEwgAqAUCZ5ERQ4EcQVdTIFNTTSBT
ZXNzaW9uIE1hbmFnZXIgPHNlc3Npb24tbWFuYWdlci1wbHVnaW4tc2lnbmVyQGFt
YXpvbi5jb20+IChBV1MgU3lzdGVtcyBNYW5hZ2VyIFNlc3Npb24gTWFuYWdlciBQ
bHVnaW4gTGludXggU2lnbmVyIEtleSkWIQR5WWNxJM4JOtUB1HosTUr/b2dX7gIe
AwIbAwIVCAAKCRAsTUr/b2dX7rO1AQCa1kig3lQ78W/QHGU76uHx3XAyv0tfpE9U
oQBCIwFLSgEA3PDHt3lZ+s6m9JLGJsy+Cp5ZFzpiF6RgluR/2gA861M=
=2DQm
-----END PGP PUBLIC KEY BLOCK-----
KEY
  gpgv --keyring "$stage/aws.gpg" --status-fd 1 "$stage/plugin.deb.sig" "$stage/plugin.deb" |
    grep '^\[GNUPG:\] VALIDSIG 7959637124CE093AD501D47A2C4D4AFF6F6757EE '
  [[ $(dpkg-deb -f "$stage/plugin.deb" Package) == "$pkg" ]]
  [[ $(dpkg-deb -f "$stage/plugin.deb" Version) == "$version-1" ]]
  [[ $(dpkg-deb -f "$stage/plugin.deb" Architecture) == amd64 ]]
  dpkg --install "$stage/plugin.deb"
else
  [[ $installed == "install ok installed $version-1" ]] || { echo 'Unexpected existing plugin version or package state' >&2; exit 1; }
  echo "Already installed: $version-1"
fi
[[ -z $(dpkg --verify "$pkg") ]]
bin=$(sudo -nu jenkins env -i PATH=/usr/local/bin:/usr/bin:/bin sh -c 'command -v session-manager-plugin')
[[ $(readlink -f "$bin") == /usr/local/sessionmanagerplugin/bin/session-manager-plugin ]]
[[ $(sudo -nu jenkins env -i HOME=/nonexistent PATH=/usr/local/bin:/usr/bin:/bin "$bin" --version) == "$version" ]]
echo "Verified as jenkins: $bin $version"
