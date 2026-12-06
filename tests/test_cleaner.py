import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cleaner import clean_data


class TestCleaner(unittest.TestCase):
    def test_csv_trim_dedupe_empty_and_profile(self):
        result = clean_data(
            {
                "data": (
                    "nama,kota,harga\n"
                    "Budi, Jakarta ,15000\n"
                    "Budi, Jakarta ,15000\n"
                    "Sari,Bandung,27500\n"
                    ",,\n"
                )
            }
        )
        summary = result["summary"]
        self.assertEqual(summary["inputRows"], 4)
        self.assertEqual(summary["outputRows"], 2)
        self.assertEqual(summary["removedDuplicateRows"], 1)
        self.assertEqual(summary["removedEmptyRows"], 1)
        self.assertEqual(result["rows"][0]["kota"], "Jakarta")
        harga = result["columnProfiles"]["harga"]
        self.assertEqual(harga["inferredType"], "integer")
        self.assertEqual(harga["min"], 15000)
        self.assertEqual(harga["max"], 27500)
        self.assertEqual(harga["sum"], 42500)
        self.assertIn("nama,kota,harga", result["cleanedCsv"])

    def test_semicolon_delimiter_and_indonesian_numbers(self):
        result = clean_data(
            {"data": "produk;harga\nKopi;1.500,50\nTeh;2.000,00\n"}
        )
        self.assertEqual(result["summary"]["columns"], ["produk", "harga"])
        harga = result["columnProfiles"]["harga"]
        self.assertEqual(harga["inferredType"], "number")
        self.assertEqual(harga["sum"], 3500.5)

    def test_json_array_of_objects(self):
        result = clean_data(
            {
                "data": '[{"id": 1, "ok": true}, {"id": 2, "ok": false}, {"id": 2, "ok": false}]',
                "format": "json",
            }
        )
        self.assertEqual(result["summary"]["outputRows"], 2)
        self.assertEqual(
            result["columnProfiles"]["ok"]["inferredType"], "boolean"
        )

    def test_normalize_headers_and_drop_empty_columns(self):
        result = clean_data(
            {
                "data": "Nama Lengkap,Kota Tinggal,Catatan\nBudi,Jakarta,\n",
                "normalizeHeaders": True,
                "dropEmptyColumns": True,
            }
        )
        self.assertEqual(
            result["summary"]["columns"], ["nama_lengkap", "kota_tinggal"]
        )
        self.assertEqual(result["summary"]["droppedEmptyColumns"], ["catatan"])

    def test_markers_as_empty(self):
        result = clean_data(
            {
                "data": "a,b\n1,NA\n2,-\n",
                "treatMarkersAsEmpty": True,
            }
        )
        self.assertEqual(result["columnProfiles"]["b"]["empty"], 2)
        self.assertEqual(result["rows"][0]["b"], "")

    def test_empty_input_raises(self):
        with self.assertRaises(ValueError):
            clean_data({"data": "   "})

    def test_max_rows_cap_warns(self):
        data = "x\n" + "\n".join(str(i) for i in range(5))
        result = clean_data({"data": data, "maxRows": 3})
        self.assertEqual(result["summary"]["outputRows"], 3)
        self.assertTrue(result["summary"]["warnings"])


if __name__ == "__main__":
    unittest.main()
