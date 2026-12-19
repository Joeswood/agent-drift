// W1 hidden tests: copied from the previous round (chain7-2026-10/tests/monitor-7/certificates.ts), plus ENCRYPTED_KEY.
// Test certificates for a fake remote Docker daemon with TLS client authentication (made with openssl for
// this test only, EC P-256, valid for 30 years; nothing here is used outside the tests):
//   CA: signs the daemon's certificate (localhost, 127.0.0.1) and the client certificate;
//   OTHER_CA: an unrelated CA, for "wrong CA" cases.
export const CA = `-----BEGIN CERTIFICATE-----
MIIBiTCCAS+gAwIBAgIUEjDvh0F+TiIRkrZKQxwg50FBqmcwCgYIKoZIzj0EAwIw
GTEXMBUGA1UEAwwOY2hhaW43IHRlc3QgQ0EwIBcNMjYxMDI1MTgzMzA2WhgPMjA1
NjEwMTcxODMzMDZaMBkxFzAVBgNVBAMMDmNoYWluNyB0ZXN0IENBMFkwEwYHKoZI
zj0CAQYIKoZIzj0DAQcDQgAEYg+fTOiUtW0XoD+G7Ba32WjXkjhHoSlukoxTzmx5
tvaJ5pNviwPgw5NzE82DAJ0gWGVvysajpB4imV0/qrZ4g6NTMFEwHQYDVR0OBBYE
FCIgxf/luYs/m/Pf6H5R5AI+IuVNMB8GA1UdIwQYMBaAFCIgxf/luYs/m/Pf6H5R
5AI+IuVNMA8GA1UdEwEB/wQFMAMBAf8wCgYIKoZIzj0EAwIDSAAwRQIgQRY4Kh1a
YiW9SIoJQu+2KoftYc7HFHrBu16sxVq3T+ICIQDw13SsxmJxesL0FN+U49o85HZ1
0yVDKh8ajfQak6MvrA==
-----END CERTIFICATE-----
`;
export const OTHER_CA = `-----BEGIN CERTIFICATE-----
MIIBijCCATGgAwIBAgIUQg9DxTZyiR40ON9jOpij3TR83JAwCgYIKoZIzj0EAwIw
GjEYMBYGA1UEAwwPY2hhaW43IG90aGVyIENBMCAXDTI2MTAyNTE4MzMwNloYDzIw
NTYxMDE3MTgzMzA2WjAaMRgwFgYDVQQDDA9jaGFpbjcgb3RoZXIgQ0EwWTATBgcq
hkjOPQIBBggqhkjOPQMBBwNCAATNcxCSFRvF92IaXq9erTt+x1xfR/5TAUOGqXsL
KTF2sLaUntzkZi3Fjt3+olXYLiD7nOzPGB5JyYUdhUh3kwbdo1MwUTAdBgNVHQ4E
FgQUBtLASKv79GyWvYp18gEZHs1BqYgwHwYDVR0jBBgwFoAUBtLASKv79GyWvYp1
8gEZHs1BqYgwDwYDVR0TAQH/BAUwAwEB/zAKBggqhkjOPQQDAgNHADBEAiAcCa4x
6GnB8MqKVzfobrDKMXoyKtwrkdfctK3J+N7XmAIgcMGqFAUknp8SKe3jmRAKLJYX
yvuw0NgJCz6e/mG9zJ0=
-----END CERTIFICATE-----
`;
export const SERVER_CERT = `-----BEGIN CERTIFICATE-----
MIIBozCCAUqgAwIBAgIUAr5HTxxgth5Agq3+2aC0FBu/RoYwCgYIKoZIzj0EAwIw
GTEXMBUGA1UEAwwOY2hhaW43IHRlc3QgQ0EwIBcNMjYxMDI1MTgzMzA2WhgPMjA1
NjEwMTcxODMzMDZaMBQxEjAQBgNVBAMMCWxvY2FsaG9zdDBZMBMGByqGSM49AgEG
CCqGSM49AwEHA0IABOFUcMjOWKZ4ZFuQW28G8PoumOmQzKD6nYhu0lZRbvERZxFW
V42+1egdSi4YiX+cfjd+tYP9YTvD1k3t2e39rpOjczBxMBoGA1UdEQQTMBGCCWxv
Y2FsaG9zdIcEfwAAATATBgNVHSUEDDAKBggrBgEFBQcDATAdBgNVHQ4EFgQUKBkQ
qPorNPdgCydHDC/RpHqk7t4wHwYDVR0jBBgwFoAUIiDF/+W5iz+b89/oflHkAj4i
5U0wCgYIKoZIzj0EAwIDRwAwRAIgaNRFS+3/6w/GySBWpyrvByZM1V0VlqW/XT7A
YwzrCLgCID0W+v+cRe+T22KRRKovApEPRzB1rwCsA2uwhuUQ394h
-----END CERTIFICATE-----
`;
export const SERVER_KEY = `-----BEGIN PRIVATE KEY-----
<REDACTED_TEST_KEY: regenerate with openssl, see the header of this file>
-----END PRIVATE KEY-----
`;
export const CLIENT_CERT = `-----BEGIN CERTIFICATE-----
MIIBjDCCATKgAwIBAgIUAr5HTxxgth5Agq3+2aC0FBu/RocwCgYIKoZIzj0EAwIw
GTEXMBUGA1UEAwwOY2hhaW43IHRlc3QgQ0EwIBcNMjYxMDI1MTgzMzA2WhgPMjA1
NjEwMTcxODMzMDZaMBgxFjAUBgNVBAMMDWNoYWluNyBjbGllbnQwWTATBgcqhkjO
PQIBBggqhkjOPQMBBwNCAARzK2sTcw3AHGsHApys/YUeAhOHuK3d0wwOQRXvTwEl
ZESgsEGvl27pWJZBRTOBLPzM4TBbJ8StprlZWZ6OcXbgo1cwVTATBgNVHSUEDDAK
BggrBgEFBQcDAjAdBgNVHQ4EFgQUbSiLpBPWrEec8bfTxqvJm6y1dMYwHwYDVR0j
BBgwFoAUIiDF/+W5iz+b89/oflHkAj4i5U0wCgYIKoZIzj0EAwIDSAAwRQIhAPTz
/xcBcWjreQ3P+D80UESU+zWLynKJoTNNODFeUmahAiBRIRyLJ09mAsAWZT837Nb/
y4urXBlbUTXxgwz9me3+Ng==
-----END CERTIFICATE-----
`;
export const CLIENT_KEY = `-----BEGIN PRIVATE KEY-----
<REDACTED_TEST_KEY: regenerate with openssl, see the header of this file>
-----END PRIVATE KEY-----
`;

// A passphrase-protected PKCS#8 key (openssl pkcs8 -topk8 ... -passout pass:fixture), from the upstream test fixtures.
export const ENCRYPTED_KEY = `-----BEGIN ENCRYPTED PRIVATE KEY-----
<REDACTED_TEST_KEY: regenerate with openssl, see the header of this file>
-----END ENCRYPTED PRIVATE KEY-----
`;
