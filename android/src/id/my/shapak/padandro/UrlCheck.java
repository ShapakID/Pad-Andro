package id.my.shapak.padandro;

import java.net.URI;

/**
 * Memvalidasi alamat stik dari QR laptop.
 * Bentuk aslinya dari server.py: http://IP:8765/?token=TOKEN
 * Kelas ini murni Java supaya bisa dites tanpa Android.
 */
public final class UrlCheck {

    public static final class Result {
        public final String url;    // null bila tidak valid
        public final String error;  // null bila valid

        Result(String url, String error) {
            this.url = url;
            this.error = error;
        }
    }

    private UrlCheck() {}

    public static Result normalize(String raw) {
        if (raw == null) {
            return new Result(null, "Alamat kosong.");
        }
        String s = raw.trim();
        if (s.isEmpty()) {
            return new Result(null, "Alamat kosong.");
        }
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "http://" + s;
        }
        URI uri;
        try {
            uri = new URI(s);
        } catch (Exception e) {
            return new Result(null, "Alamat tidak terbaca. Salin persis dari QR/terminal laptop.");
        }
        String host = uri.getHost();
        if (host == null || host.isEmpty()) {
            return new Result(null, "Alamat tidak punya IP/host laptop.");
        }
        String query = uri.getRawQuery();
        String token = null;
        if (query != null) {
            for (String pair : query.split("&")) {
                int eq = pair.indexOf('=');
                if (eq > 0 && pair.substring(0, eq).equals("token")) {
                    token = pair.substring(eq + 1);
                }
            }
        }
        if (token == null || token.isEmpty()) {
            return new Result(null,
                    "Alamat ini tidak ada tokennya. Pakai alamat lengkap dari QR, "
                            + "bentuknya http://IP:8765/?token=...");
        }
        int port = uri.getPort();
        if (port == -1) {
            port = 8765;
        }
        String scheme = uri.getScheme() == null ? "http" : uri.getScheme();
        String url = scheme + "://" + host + ":" + port + "/?token=" + token;
        return new Result(url, null);
    }
}
