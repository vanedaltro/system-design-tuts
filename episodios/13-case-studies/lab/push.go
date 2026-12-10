// Materializa os IDs visíveis na caixa de cada destinatário.
package main

import (
	"bufio"
	"fmt"
	"os"
	"sort"
	"strconv"
	"strings"
)

type Post struct {
	id, author, visibility string
	t                      int64
}

type Query struct {
	viewer string
	k      int
}

func atoi(s string, bits int) int64 {
	n, err := strconv.ParseInt(s, 10, bits)
	if err != nil {
		panic(err)
	}
	return n
}

func main() {
	followers := map[string]map[string]bool{}
	posts := map[string]Post{}
	var queries []Query
	in := bufio.NewScanner(os.Stdin)
	for in.Scan() {
		row := strings.Fields(in.Text())
		switch row[0] {
		case "F":
			follower, author := row[1], row[2]
			if followers[author] == nil {
				followers[author] = map[string]bool{}
			}
			followers[author][follower] = true
		case "P":
			p := Post{row[1], row[2], row[4], atoi(row[3], 64)}
			if p.visibility != "public" && p.visibility != "private" {
				panic("visibilidade inválida")
			}
			if old, ok := posts[p.id]; ok && old != p {
				panic("mesmo ID com conteúdo diferente")
			}
			posts[p.id] = p
		case "Q":
			queries = append(queries, Query{row[1], int(atoi(row[2], 32))})
		default:
			panic("linha inválida")
		}
	}
	if err := in.Err(); err != nil {
		panic(err)
	}

	inboxes := map[string][]Post{}
	pushCopies := 0
	for _, p := range posts {
		inboxes[p.author] = append(inboxes[p.author], p)
		if p.visibility == "public" {
			for follower := range followers[p.author] {
				if follower != p.author {
					inboxes[follower] = append(inboxes[follower], p)
					pushCopies++
				}
			}
		}
	}

	if os.Getenv("FEED_STATS") == "1" {
		fmt.Fprintf(os.Stderr, "push=%d pull=0\n", pushCopies)
	}

	for _, q := range queries {
		rows := inboxes[q.viewer]
		sort.Slice(rows, func(i, j int) bool {
			if rows[i].t != rows[j].t {
				return rows[i].t > rows[j].t
			}
			return rows[i].id < rows[j].id
		})
		ids := make([]string, 0)
		for i := 0; i < len(rows) && i < q.k; i++ {
			ids = append(ids, rows[i].id)
		}
		fmt.Printf("%s|%s\n", q.viewer, strings.Join(ids, ","))
	}
}
