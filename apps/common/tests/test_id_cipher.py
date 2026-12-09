import base64

from django.contrib.auth.models import User
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.common.serializers.id_token_serializer import MAX_BATCH
from apps.common.services import id_cipher
from apps.common.views.id_token_view import IdTokenDecodeView, IdTokenEncodeView
from core.serializers.encoded_id_field import EncodedIdField, decode_id_param

# Deterministic test-only keys (not real secrets).
K1 = base64.b64encode(bytes(range(32))).decode()
K2 = base64.b64encode(bytes(range(32, 64))).decode()
KEYS1 = f"1:{K1}"
KEYS12 = f"1:{K1},2:{K2}"


@override_settings(ID_CIPHER_KEYS=KEYS1, ID_CIPHER_ACTIVE_VERSION=1, ID_CIPHER_ACCEPT_LEGACY_IDS=False)
class IdCipherTests(SimpleTestCase):
    def test_round_trip_and_random_nonce(self):
        a = id_cipher.encode_id("satellite", 42)
        b = id_cipher.encode_id("satellite", 42)
        self.assertTrue(a.startswith("v1."))
        self.assertNotEqual(a, b)
        self.assertEqual(id_cipher.decode_id("satellite", a), 42)
        self.assertEqual(id_cipher.decode_id("satellite", b), 42)

    def test_tampered_token(self):
        token = id_cipher.encode_id("satellite", 42)
        raw = bytearray(base64.urlsafe_b64decode(token[3:] + "=="))
        raw[-1] ^= 1
        bad = "v1." + base64.urlsafe_b64encode(bytes(raw)).rstrip(b"=").decode()
        with self.assertRaises(id_cipher.InvalidIdToken):
            id_cipher.decode_id("satellite", bad)

    def test_malformed_tokens(self):
        for bad in ["", "abc", "v1.", "v1.!!!", "v1.AAAA", "42", "v.abc", None, 5, "v1.abc.def"]:
            with self.subTest(bad=bad), self.assertRaises(id_cipher.InvalidIdToken):
                id_cipher.decode_id("satellite", bad)

    def test_wrong_resource_aad(self):
        token = id_cipher.encode_id("satellite", 7)
        with self.override_resources({"satellite", "other"}):
            with self.assertRaises(id_cipher.InvalidIdToken):
                id_cipher.decode_id("other", token)

    def override_resources(self, resources):
        from unittest import mock
        return mock.patch.object(id_cipher, "ALLOWED_RESOURCES", frozenset(resources))

    def test_unknown_resource(self):
        with self.assertRaises(id_cipher.UnknownResource):
            id_cipher.encode_id("nope", 1)
        with self.assertRaises(id_cipher.UnknownResource):
            id_cipher.decode_id("nope", "v1.abc")

    def test_unknown_version(self):
        token = id_cipher.encode_id("satellite", 5)
        with self.assertRaises(id_cipher.InvalidIdToken):
            id_cipher.decode_id("satellite", "v9." + token[3:])

    def test_invalid_ids_on_encode(self):
        for bad in [0, -1, True, "1", 1.5, None, 2**63]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                id_cipher.encode_id("satellite", bad)

    def test_key_rotation(self):
        old = id_cipher.encode_id("satellite", 11)
        with override_settings(ID_CIPHER_KEYS=KEYS12, ID_CIPHER_ACTIVE_VERSION=2):
            new = id_cipher.encode_id("satellite", 11)
            self.assertTrue(new.startswith("v2."))
            self.assertEqual(id_cipher.decode_id("satellite", old), 11)
            self.assertEqual(id_cipher.decode_id("satellite", new), 11)
        # Retired key 1 -> old token no longer decodes.
        with override_settings(ID_CIPHER_KEYS=f"2:{K2}", ID_CIPHER_ACTIVE_VERSION=2):
            with self.assertRaises(id_cipher.InvalidIdToken):
                id_cipher.decode_id("satellite", old)

    def test_missing_keys_not_debug(self):
        with override_settings(ID_CIPHER_KEYS="", DEBUG=False):
            with self.assertRaises(ImproperlyConfigured):
                id_cipher.encode_id("satellite", 1)

    def test_bad_key_config(self):
        for raw in ["1:abc", "x:" + K1, "1:" + base64.b64encode(b"short").decode(), "nocolon"]:
            with self.subTest(raw=raw), override_settings(ID_CIPHER_KEYS=raw):
                with self.assertRaises(ImproperlyConfigured):
                    id_cipher.encode_id("satellite", 1)

    def test_active_version_without_key(self):
        with override_settings(ID_CIPHER_ACTIVE_VERSION=3):
            with self.assertRaises(ImproperlyConfigured):
                id_cipher.encode_id("satellite", 1)


@override_settings(ID_CIPHER_KEYS=KEYS1, ID_CIPHER_ACTIVE_VERSION=1)
class DecodeHelperTests(SimpleTestCase):
    @override_settings(ID_CIPHER_ACCEPT_LEGACY_IDS=False)
    def test_legacy_off_rejects_numeric(self):
        for legacy in ["12", 12]:
            with self.subTest(legacy=legacy), self.assertRaises(ValidationError):
                decode_id_param("satellite", legacy)

    @override_settings(ID_CIPHER_ACCEPT_LEGACY_IDS=True)
    def test_legacy_on_accepts_numeric_and_tokens(self):
        self.assertEqual(decode_id_param("satellite", "12"), 12)
        self.assertEqual(decode_id_param("satellite", 12), 12)
        self.assertEqual(decode_id_param("satellite", id_cipher.encode_id("satellite", 9)), 9)
        for bad in ["0", "-1", "1.5", 0, True, "garbage"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                decode_id_param("satellite", bad)

    @override_settings(ID_CIPHER_ACCEPT_LEGACY_IDS=False)
    def test_tampered_and_unknown_resource_raise_validation_error(self):
        with self.assertRaises(ValidationError):
            decode_id_param("satellite", "v1.AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
        with self.assertRaises(ValidationError):
            decode_id_param("nope", "v1.abc")

    @override_settings(ID_CIPHER_ACCEPT_LEGACY_IDS=False)
    def test_field(self):
        field = EncodedIdField(resource="satellite")
        token = field.to_representation(5)
        self.assertEqual(field.to_internal_value(token), 5)
        with self.assertRaises(ValidationError):
            field.to_internal_value("bad")
        with self.assertRaises(ValueError):
            EncodedIdField(resource="nope")


@override_settings(ID_CIPHER_KEYS=KEYS1, ID_CIPHER_ACTIVE_VERSION=1, ID_CIPHER_ACCEPT_LEGACY_IDS=False)
class IdTokenApiTests(SimpleTestCase):
    """Views are called directly with force_authenticate (no DB needed)."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User(username="tester")  # unsaved: IsAuthenticated only checks the flag

    def _call(self, view, body, authenticated=True):
        request = self.factory.post("/x", body, format="json")
        if authenticated:
            force_authenticate(request, user=self.user)
        response = view.as_view()(request)
        response.render()
        return response

    def test_encode_decode_round_trip_keeps_order(self):
        res = self._call(IdTokenEncodeView, {"resource": "satellite", "ids": [3, 1, 2]})
        self.assertEqual(res.status_code, 200)
        tokens = res.data["tokens"]
        self.assertEqual(len(tokens), 3)
        res = self._call(IdTokenDecodeView, {"resource": "satellite", "tokens": tokens})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["ids"], [3, 1, 2])

    def test_auth_required(self):
        for view, body in [
            (IdTokenEncodeView, {"resource": "satellite", "ids": [1]}),
            (IdTokenDecodeView, {"resource": "satellite", "tokens": ["x"]}),
        ]:
            res = self._call(view, body, authenticated=False)
            self.assertIn(res.status_code, (401, 403))

    def test_encode_invalid_input(self):
        bad_bodies = [
            {},
            {"resource": "satellite"},
            {"ids": [1]},
            {"resource": "nope", "ids": [1]},
            {"resource": "satellite", "ids": []},
            {"resource": "satellite", "ids": [0]},
            {"resource": "satellite", "ids": [-5]},
            {"resource": "satellite", "ids": ["abc"]},
            {"resource": "satellite", "ids": [1.5]},
            {"resource": "satellite", "ids": list(range(1, MAX_BATCH + 2))},
        ]
        for body in bad_bodies:
            with self.subTest(body=str(body)[:60]):
                res = self._call(IdTokenEncodeView, body)
                self.assertEqual(res.status_code, 400)
                self.assertEqual(res.data["code"], "validation_error")

    def test_batch_cap_boundary(self):
        res = self._call(IdTokenEncodeView, {"resource": "satellite", "ids": list(range(1, MAX_BATCH + 1))})
        self.assertEqual(res.status_code, 200)

    def test_decode_invalid_input(self):
        good = id_cipher.encode_id("satellite", 1)
        bad_bodies = [
            {},
            {"resource": "satellite"},
            {"resource": "nope", "tokens": [good]},
            {"resource": "satellite", "tokens": []},
            {"resource": "satellite", "tokens": ["garbage"]},
            {"resource": "satellite", "tokens": [good, "v9.AAAA"]},
            {"resource": "satellite", "tokens": ["12"]},  # numeric, legacy off
            {"resource": "satellite", "tokens": [good] * (MAX_BATCH + 1)},
        ]
        for body in bad_bodies:
            with self.subTest(body=str(body)[:60]):
                res = self._call(IdTokenDecodeView, body)
                self.assertEqual(res.status_code, 400)
                self.assertNotIn("crypt", str(res.data).lower())

    @override_settings(ID_CIPHER_ACCEPT_LEGACY_IDS=True)
    def test_decode_legacy_numeric_when_enabled(self):
        res = self._call(IdTokenDecodeView, {"resource": "satellite", "tokens": ["12"]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["ids"], [12])
