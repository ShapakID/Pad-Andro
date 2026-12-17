import id.my.shapak.padandro.UrlCheck;

/** Tes logika parsing alamat, jalan di JVM biasa: lihat build.sh --test */
public class UrlCheckTest {
    static int gagal = 0;

    static void cek(String nama, String input, String urlHarap) {
        UrlCheck.Result r = UrlCheck.normalize(input);
        boolean ok = urlHarap == null ? r.url == null : urlHarap.equals(r.url);
        System.out.println((ok ? "PASS " : "FAIL ") + nama + " -> "
                + (r.url != null ? r.url : "error: " + r.error));
        if (!ok) gagal++;
    }

    public static void main(String[] args) {
        cek("url QR persis", "http://192.168.1.10:8765/?token=abc123",
                "http://192.168.1.10:8765/?token=abc123");
        cek("tanpa skema", "192.168.1.10:8765/?token=abc123",
                "http://192.168.1.10:8765/?token=abc123");
        cek("tanpa port jadi 8765", "http://192.168.1.10/?token=abc123",
                "http://192.168.1.10:8765/?token=abc123");
        cek("spasi di pinggir", "  http://10.0.0.5:9000/?token=x-y_z  ",
                "http://10.0.0.5:9000/?token=x-y_z");
        cek("tanpa token ditolak", "http://192.168.1.10:8765/", null);
        cek("token kosong ditolak", "http://192.168.1.10:8765/?token=", null);
        cek("kosong ditolak", "", null);
        cek("null ditolak", null, null);
        cek("teks acak ditolak", "halo dunia", null);
        if (gagal > 0) {
            System.out.println(gagal + " tes GAGAL");
            System.exit(1);
        }
        System.out.println("Semua tes UrlCheck PASS");
    }
}
