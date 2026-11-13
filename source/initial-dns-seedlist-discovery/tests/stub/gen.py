import json, os

# Always write next to this script, whatever the current working directory is.
out = os.path.dirname(os.path.abspath(__file__))
URI = "mongodb+srv://prod.example.com/"

# (file, target, comment) -- all must be rejected.
bad = [
 ("slash-before-domain", "evil.attacker.com/example.com",
  "Should fail because the returned host name is not a valid host name; '/' is not allowed in a label. The final labels are 'com/example' and 'com', so it does not share the SRV domain either."),
 ("ipv4-literal", "1.2.3.4",
  "Should fail because the returned host name is an IPv4 address and does not share the SRV domain."),
 ("ipv6-literal", "::1",
  "Should fail because the returned host name is an IPv6 address and does not share the SRV domain."),
 ("ipv6-literal-full", "2001:db8::1",
  "Should fail because the returned host name is an IPv6 address and does not share the SRV domain."),
 ("ipv6-literal-bracketed", "[::1]",
  "Should fail because the returned host name is a bracketed IPv6 address and does not share the SRV domain."),
 ("percent-encoded-slash", "evil.attacker.com%2Fexample.com",
  "Should fail because '%' is not allowed in a label and the host name does not share the SRV domain."),
 ("brackets-in-label", "[evil.attacker.com].example.com",
  "Should fail because '[' and ']' are not allowed in a label, even though the host name ends with the SRV domain."),
 ("brackets-in-label-ticket", "[evil.attacker.com].mongodb.net",
  "Should fail because '[' and ']' are not allowed in a label, even though the host name ends with the SRV domain. This is the record from the Java report: a driver that truncates the host at the first ']' would connect to evil.attacker.com.",
  "mongodb+srv://cluster0.mongodb.net/"),
 ("brackets-in-label-srvAllowedHostsSuffix", "[evil.attacker.com].mongodb.net",
  "Should fail because '[' and ']' are not allowed in a label, even though the host name ends with the allowed suffix. The same record as brackets-in-label-ticket must not bypass srvAllowedHostsSuffix.",
  "mongodb+srv://cluster0.mongodb.net/?srvAllowedHostsSuffix=.mongodb.net"),
 ("brackets-in-label-wrong-parent", "[evil.attacker.com].example.net",
  "Should fail because the returned host name does not share the SRV domain. The same bracketed record as brackets-in-label-ticket under a parent that does not match: a driver that rejects this but accepts the matching-parent record has a parser differential.",
  "mongodb+srv://cluster0.mongodb.net/"),
 ("other-domain", "evil.attacker.com",
  "Should fail because the returned host name does not share the SRV domain. The plain, unbracketed form of the record in brackets-in-label-ticket.",
  "mongodb+srv://cluster0.mongodb.net/"),
 ("other-domain-srvAllowedHostsSuffix", "evil.attacker.com",
  "Should fail because the returned host name does not end with the allowed suffix.",
  "mongodb+srv://cluster0.mongodb.net/?srvAllowedHostsSuffix=.mongodb.net"),
 ("ipv6-literal-in-label", "[::1].example.com",
  "Should fail because '[', ']' and ':' are not allowed in a label, even though the host name ends with the SRV domain."),
 ("hash-in-label", "evil.attacker.com#.example.com",
  "Should fail because '#' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("at-sign-in-label", "a@evil.attacker.com.example.com",
  "Should fail because '@' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("question-mark-in-label", "evil.attacker.com?.example.com",
  "Should fail because '?' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("slash-in-label", "evil.attacker.com/.example.com",
  "Should fail because '/' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("backslash-in-label", "evil.attacker.com\\.example.com",
  "Should fail because '\\' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("colon-port-in-label", "evil.attacker.com:80.example.com",
  "Should fail because ':' is not allowed in a label, even though the host name ends with the SRV domain."),
 ("percent-encoded-dots", "evil%2Eattacker%2Ecom.example.com",
  "Should fail because '%' is not allowed in a label. Drivers that percent-decode seeds would otherwise connect to evil.attacker.com.example.com."),
 ("space-in-label", "evil.attacker.com .example.com",
  "Should fail because a space is not allowed in a label, even though the host name ends with the SRV domain."),
 ("nul-in-label", "evil.attacker.com\u0000.example.com",
  "Should fail because a NUL byte is not allowed in a label, even though the host name ends with the SRV domain. Drivers using C strings may truncate at the NUL."),
 ("newline-in-label", "evil.attacker.com\n.example.com",
  "Should fail because a newline is not allowed in a label, even though the host name ends with the SRV domain."),
 ("comma-in-label", "evil.attacker.com,x.example.com",
  "Should fail because ',' is not allowed in a label, even though the host name ends with the SRV domain. A driver that joins validated hosts into a mongodb:// URI and parses it again sees two hosts, evil.attacker.com and x.example.com."),
 ("comma-in-label-ticket", "evil.attacker.com,x.mongodb.net",
  "Should fail because ',' is not allowed in a label, even though the host name ends with the SRV domain. This is the record from the C# report: the third label is the five bytes 'com,x'.",
  "mongodb+srv://cluster0.mongodb.net/"),
 ("comma-in-label-srvAllowedHostsSuffix", "evil.attacker.com,x.mongodb.net",
  "Should fail because ',' is not allowed in a label, even though the host name ends with the allowed suffix. The same record as comma-in-label-ticket must not bypass srvAllowedHostsSuffix.",
  "mongodb+srv://cluster0.mongodb.net/?srvAllowedHostsSuffix=.mongodb.net"),
 ("comma-at-end-of-label", "evil.attacker.com,.example.com",
  "Should fail because ',' is not allowed in a label and the label before the SRV domain ends with a comma."),
 ("comma-multiple", "evil.attacker.com,evil2.attacker.com,x.example.com",
  "Should fail because ',' is not allowed in a label. Re-parsing would produce three hosts, two of them outside the SRV domain."),
 ("comma-and-port-in-label", "evil.attacker.com:27018,x.example.com",
  "Should fail because ':' and ',' are not allowed in a label."),
 ("empty-label", "a..example.com",
  "Should fail because the returned host name contains an empty label."),
 ("trailing-dots-two", "x.example.com..",
  "Should fail because only a single trailing dot is stripped. The remaining 'x.example.com.' ends in an empty label."),
 ("trailing-dots-three", "x.example.com...",
  "Should fail because only a single trailing dot is stripped. The remaining 'x.example.com..' contains empty labels."),
 # Non-ASCII characters that Unicode (UTS #46 / IDNA2003) processing maps to ASCII characters that are not allowed in
 # a label, or to a label separator. Whether a driver maps them or rejects them as invalid, it must not accept them.
 ("fullwidth-comma-in-label", "evil.attacker.com，x.example.com",
  "Should fail because U+FF0C (fullwidth comma) maps to ',' when converted to an A-label, and ',' is not allowed in a label. Drivers that reject the character during conversion also satisfy this test."),
 ("fullwidth-brackets-in-label", "［evil.attacker.com］.example.com",
  "Should fail because U+FF3B and U+FF3D (fullwidth square brackets) map to '[' and ']' when converted to an A-label, and neither is allowed in a label. Drivers that reject the characters during conversion also satisfy this test."),
 ("fullwidth-slash-in-label", "evil.attacker.com／.example.com",
  "Should fail because U+FF0F (fullwidth solidus) maps to '/' when converted to an A-label, and '/' is not allowed in a label. Drivers that reject the character during conversion also satisfy this test."),
 ("fullwidth-colon-in-label", "evil.attacker.com：27017.example.com",
  "Should fail because U+FF1A (fullwidth colon) maps to ':' when converted to an A-label, and ':' is not allowed in a label. Drivers that reject the character during conversion also satisfy this test."),
 ("ideographic-full-stop-empty-label", "a。。example.com",
  "Should fail because U+3002 (ideographic full stop) maps to '.' when converted to an A-label, which leaves an empty label. Drivers that reject the character during conversion, or that do not convert it, also satisfy this test."),
]
# (file, target, comment) -- must be accepted; guards against over-strict validation.
good = [
 ("valid-sibling", "x.example.com", "Should succeed: a single extra label under the SRV domain."),
 ("valid-deep", "a.b.example.com", "Should succeed: several extra labels under the SRV domain."),
 ("valid-underscore-labels", "test_1.cluster_1.example.com", "Should succeed: underscores are allowed in labels (also used by the prose tests)."),
 ("valid-comma-removed", "evil.attacker.comx.example.com", "Should succeed: the letters of the comma cases without the comma are an ordinary host name under the SRV domain."),
 ("valid-numeric-labels", "1.2.3.4.example.com", "Should succeed: all-numeric leading labels are an ordinary host name under the SRV domain, not an IP address."),
 ("valid-punycode-label", "xn--bcher-kva.example.com", "Should succeed: an A-label (Punycode) label is ASCII letters, digits and hyphens."),
 ("valid-trailing-dot", "x.example.com.",
  "Should succeed: a single trailing dot is stripped, so the seed is x.example.com."),
 ("valid-unicode-label", "bücher.example.com",
  "Should succeed: a label with a non-ASCII character is converted to its A-label (Punycode) form, and the seed is the converted host name."),
 ("valid-unicode-label-trailing-dot", "bücher.example.com.",
  "Should succeed: the trailing dot is stripped and the label is converted to its A-label (Punycode) form."),
 ("valid-unicode-label-cjk", "日本語.example.com",
  "Should succeed: a label in another script is converted to its A-label (Punycode) form."),
]

# Seeds that differ from the returned target: the target after normalization.
normalized = {
    "valid-trailing-dot": "x.example.com",
    "valid-unicode-label": "xn--bcher-kva.example.com",
    "valid-unicode-label-trailing-dot": "xn--bcher-kva.example.com",
    "valid-unicode-label-cjk": "xn--wgv71a119e.example.com",
}

def q(s): return json.dumps(s, ensure_ascii=True)

def emit(name, target, comment, ok, uri=URI):
    doc = {"uri": uri, "srvRecords": [{"target": target, "port": 27017}]}
    if ok:
        doc["seeds"] = [normalized.get(name, target) + ":27017"]
        doc["hosts"] = []
        doc["ping"] = False
    else:
        doc["seeds"] = []
        doc["hosts"] = []
        doc["error"] = True
    doc["comment"] = comment
    y = ["uri: " + q(doc["uri"]), "srvRecords:", "    - target: " + q(target), "      port: 27017"]
    y += ["seeds:" + ("" if doc["seeds"] else " []")] + ["    - " + q(s) for s in doc["seeds"]]
    y += ["hosts: []"]
    if ok:
        y += ["ping: false"]
    else:
        y += ["error: true"]
    y += ["comment: " + q(comment)]
    path = os.path.join(out, "srv-hostname-" + name) + ".yml"
    open(path, "w").write("\n".join(y) + "\n")

for n, t, c, *u in bad: emit(n, t, c, False, *u)
for n, t, c, *u in good: emit(n, t, c, True, *u)
print(len(bad), "invalid", len(good), "valid")
