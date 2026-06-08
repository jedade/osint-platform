"""OSINT Platform — auth-service.

Owns: credentials, sessions, MFA challenges, OAuth bindings.
Sole issuer of JWTs (RS256) and JWKS publisher.
Knows NOTHING about business data — only identity.
"""

__version__ = "0.1.0"
