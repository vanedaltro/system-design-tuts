// Push para autores de baixo alcance; pull para autores de alto alcance.
use std::{collections::{HashMap, HashSet}, io::{self, BufRead}};

const PULL_FROM: usize = 3; // Limiar pequeno, só para exercitar os dois caminhos.

#[derive(PartialEq, Eq)]
struct Post { id: String, author: String, t: i64, public: bool }

fn main() -> io::Result<()> {
    let mut followers: HashMap<String, HashSet<String>> = HashMap::new();
    let mut following: HashMap<String, HashSet<String>> = HashMap::new();
    let mut posts = HashMap::new();
    let mut queries = Vec::new();
    for line in io::stdin().lock().lines() {
        let line = line?;
        let row: Vec<_> = line.split_whitespace().collect();
        match row.as_slice() {
            ["F", viewer, author] => {
                followers.entry((*author).into()).or_default().insert((*viewer).into());
                following.entry((*viewer).into()).or_default().insert((*author).into());
            }
            ["P", id, author, time, visibility] => {
                let p = Post { id: (*id).into(), author: (*author).into(), t: time.parse().expect("timestamp"),
                    public: match *visibility {
                        "public" => true,
                        "private" => false,
                        _ => panic!("visibilidade inválida"),
                    },
                };
                let old = posts.entry((*id).to_owned()).or_insert_with(|| Post {
                    id: p.id.clone(), author: p.author.clone(), t: p.t, public: p.public,
                });
                assert!(*old == p, "mesmo ID com conteúdo diferente");
            }
            ["Q", viewer, k] => queries.push(((*viewer).to_owned(), k.parse::<usize>().expect("k"))),
            _ => panic!("linha inválida"),
        }
    }

    let mut inboxes: HashMap<&str, Vec<&Post>> = HashMap::new();
    let mut pull: HashMap<&str, Vec<&Post>> = HashMap::new();
    let (mut push_copies, mut pull_posts) = (0, 0);
    for p in posts.values() {
        inboxes.entry(&p.author).or_default().push(p);
        if !p.public { continue; }
        if let Some(group) = followers.get(&p.author) {
            let audience = group.iter().filter(|v| *v != &p.author).count();
            if audience >= PULL_FROM {
                pull.entry(&p.author).or_default().push(p);
                pull_posts += 1;
            } else {
                for viewer in group {
                    if viewer != &p.author {
                        inboxes.entry(viewer).or_default().push(p);
                        push_copies += 1;
                    }
                }
            }
        }
    }

    if std::env::var("FEED_STATS").as_deref() == Ok("1") {
        eprintln!("push={push_copies} pull={pull_posts}");
    }

    for (viewer, k) in queries {
        let mut candidates = inboxes.get(viewer.as_str()).cloned().unwrap_or_default();
        if let Some(authors) = following.get(&viewer) {
            for author in authors {
                if author == &viewer { continue; }
                if let Some(public_posts) = pull.get(author.as_str()) {
                    candidates.extend(public_posts);
                }
            }
        }
        candidates.sort_unstable_by(|a, b| b.t.cmp(&a.t).then_with(|| a.id.cmp(&b.id)));
        candidates.dedup_by(|a, b| a.id == b.id);
        let ids: Vec<_> = candidates.into_iter().take(k).map(|p| p.id.as_str()).collect();
        println!("{viewer}|{}", ids.join(","));
    }
    Ok(())
}
