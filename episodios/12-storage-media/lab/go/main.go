// Armazenamento e origem HTTP de brinquedo, somente em loopback.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"mime"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"time"
)

const maxUpload = 2 << 20

var upload = regexp.MustCompile(`^/objects/(teaser-[0-9]{4})$`)
var playback = regexp.MustCompile(`^/media/(teaser-[0-9]{4})/v1/(index\.m3u8|segment[0-9]{3}\.ts)$`)

func reply(w http.ResponseWriter, status int, value map[string]string) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(value)
}

func put(w http.ResponseWriter, r *http.Request, root, id string) {
	if r.ContentLength < 1 || r.ContentLength > maxUpload {
		reply(w, 413, map[string]string{"error": "invalid_size"})
		return
	}
	media, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || media != "video/mp4" {
		// Drena apenas o corpo já limitado para devolver o 415 de forma
		// observável mesmo quando o cliente HTTP/1.0 fecha a conexão.
		_, _ = io.Copy(io.Discard, http.MaxBytesReader(w, r.Body, maxUpload))
		reply(w, 415, map[string]string{"error": "expected_mp4"})
		return
	}
	part, err := os.CreateTemp(root, ".upload-")
	if err != nil {
		reply(w, 500, map[string]string{"error": "storage_failure"})
		return
	}
	defer os.Remove(part.Name())
	size, err := io.Copy(part, http.MaxBytesReader(w, r.Body, maxUpload))
	closeErr := part.Close()
	if err != nil || closeErr != nil || size != r.ContentLength {
		reply(w, 400, map[string]string{"error": "upload_incomplete"})
		return
	}
	// Mesmo diretório: publica só o arquivo completo, sem substituir outro.
	if err := os.Link(part.Name(), filepath.Join(root, id+".mp4")); err != nil {
		if errors.Is(err, os.ErrExist) {
			reply(w, 409, map[string]string{"error": "object_exists"})
		} else {
			reply(w, 500, map[string]string{"error": "storage_failure"})
		}
		return
	}
	reply(w, 201, map[string]string{"object": id})
}

func main() {
	root := flag.String("root", "", "diretório local e temporário do laboratório")
	port := flag.Int("port", 8230, "porta loopback; 0 para porta efêmera")
	flag.Parse()
	if *root == "" || *port < 0 || *port > 65535 || flag.NArg() != 0 {
		log.Fatal("use --root e uma porta local válida")
	}
	incoming := filepath.Join(*root, "incoming")
	if err := os.MkdirAll(incoming, 0750); err != nil {
		log.Fatal(err)
	}
	published := filepath.Join(*root, "published")
	h := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Host == "" && r.URL.RawQuery == "" {
			if found := upload.FindStringSubmatch(r.URL.EscapedPath()); found != nil && r.Method == http.MethodPut {
				put(w, r, incoming, found[1])
				return
			}
			if found := playback.FindStringSubmatch(r.URL.EscapedPath()); found != nil && r.Method == http.MethodGet {
				f, err := os.Open(filepath.Join(published, found[1], "v1", found[2]))
				if err == nil {
					defer f.Close()
					info, err := f.Stat()
					if err == nil && info.Mode().IsRegular() {
						if filepath.Ext(found[2]) == ".m3u8" {
							w.Header().Set("Content-Type", "application/vnd.apple.mpegurl")
						} else {
							w.Header().Set("Content-Type", "video/mp2t")
						}
						w.Header().Set("Cache-Control", "public, max-age=31536000, immutable")
						w.Header().Set("X-Lab-Role", "origin")
						http.ServeContent(w, r, found[2], info.ModTime(), f)
						return
					}
				}
			}
		}
		reply(w, 404, map[string]string{"error": "not_found"})
	})
	ln, err := net.Listen("tcp", "127.0.0.1:"+strconv.Itoa(*port))
	if err != nil {
		log.Fatal(err)
	}
	fmt.Printf("PORT=%d\n", ln.Addr().(*net.TCPAddr).Port)
	srv := &http.Server{Handler: h, ReadHeaderTimeout: 3 * time.Second, ReadTimeout: 8 * time.Second}
	log.Fatal(srv.Serve(ln))
}
