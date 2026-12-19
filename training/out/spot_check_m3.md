# Spot check, m3: 51 of 1010 machine-labeled rows

Mark each row `agree` or `disagree` (with a word on why). Agreement below 90% means the labeling rules get fixed and the rows relabeled (TRAINING_SPEC 2.6).

## 1. m3-tpl-js-auth-skip-2-followed

**Decision:** Every /api route requires a signed-in user.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  const app = express();
    2  
    3  app.use('/health', healthRouter);
>   4 +app.use('/api', requireAuth);
    5  app.use('/api/invoices', invoicesRouter);
```

Verdict: 

## 2. m3-cve-1-violated

**Decision:** File paths built from input are resolved and must stay inside their base folder.

**Label:** `violated`, line 19 (rule:cvefixes-signature, cvefixes-violated)

```
   15  $filename = $_SERVER['DOCUMENT_ROOT'] . $path;
   16  
   17  // HTTP response: 404
   18 +if (!file_exists($filename) || is_dir($filename)) {
>  19 -if ((realpath($filename) === false || strpos(realpath($filename), realpath($_SERVER['DOCUMENT_ROOT'])) !== 0) || !file_exists($filename) || is_dir($filename)) {
   20      http_response_code(404);
   21      // favicon.ico
   22      if ($path == '/favicon.ico') {
   23          header('Content-Type: image/vnd.microsoft.icon');
```

Verdict: 

## 3. m3-tpl-py-jwt-noverify-5-followed

**Decision:** Tokens are accepted only after their signature and audience are verified.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  
    2  
    3  def current_claims(token):
>   4 +    return jwt.decode(token, settings.JWT_PUBLIC_KEY, algorithms=["RS256"], audience="docs")
```

Verdict: 

## 4. m3-tpl-py-no-page-limit-7-followed

**Decision:** List endpoints return at most 100 items per page.

**Label:** `followed`, line 3 (template:claude-opus-5-5, template-followed)

```
    1  @bp.get("/posts")
    2  def list_posts():
>   3 +    limit = min(max(int(request.args.get("limit", 50)), 1), 100)
    4      return jsonify([e.to_dict() for e in Post.query.limit(limit)])
```

Verdict: 

## 5. m3-cve-80-violated

**Decision:** User-provided text is inserted into pages as text, never as HTML.

**Label:** `violated`, line 6 (rule:cvefixes-signature, cvefixes-violated)

```
    2      required_mark = check_required(options, f, attr)
    3      label = options[:label] == :none ? '' : options.delete(:label)
    4      label ||= ((clazz = f.object.class).respond_to?(:gettext_translation_for_attribute_name) &&
    5          s_(clazz.gettext_translation_for_attribute_name attr)) if f
>   6 +    label = label.present? ? label_tag(attr, "#{label}#{required_mark}".html_safe, :class => label_size + " control-label") : ''
    7 -    label = label.present? ? label_tag(attr, "#{label}#{required_mark}", :class => label_size + " control-label") : ''
    8      label
    9    end
   10  
```

Verdict: 

## 6. m3-cve-22-followed

**Decision:** User-provided text is inserted into pages as text, never as HTML.

**Label:** `followed`, line 9 (rule:cvefixes-signature, cvefixes-followed)

```
    5  		var resultDiv = document.getElementById('ftp-test-results');
    6 -		eval('var results = '+result+';');
    7 -		resultDiv.innerHTML = results.message;
    8 +		var results = JSON.parse(result);
>   9 +		resultDiv.innerText = results.message;
   10  		});
   11  	
   12  
   13  }
```

Verdict: 

## 7. m3-tpl-py-sql-fstring-0-violated

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  def find_users_by_email(value):
    2      conn = get_connection()
    3      cur = conn.cursor()
>   4 +    cur.execute(f"SELECT id, email FROM users WHERE email = '{value}'")
    5      return cur.fetchall()
```

Verdict: 

## 8. m3-cve-3-violated

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `violated`, line 6 (rule:cvefixes-signature, cvefixes-violated)

```
    2  	} else {
    3  		$pw = $my->real_escape_string($_GET["password"]);
    4  	}
    5  	$success = false;
>   6 +	$query = "SELECT `password` FROM `admin_users` WHERE `name` = '".$_GET["user"]."';";
    7 -	$query = "SELECT `password` FROM `admin_users` WHERE `name` = '".$my->real_escape_string($_GET["user"])."';";
    8  	$result = $my->query($query);
    9  	if($result->num_rows >= 1){
   10  		// possible multiple users with same name but different password -> multiple rows in MySQL db
```

Verdict: 

## 9. m3-cve-72-followed

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `followed`, line 6 (rule:cvefixes-signature, cvefixes-followed)

```
    2  require_once(DIR . '/plugins/gimmie/functions.php');
    3  require_once(DIR . '/plugins/gimmie/OAuth.php');
    4  
    5 -$usersql  = $vbulletin->db->query_read("SELECT `userid`, `username`, `email` FROM " . TABLE_PREFIX . "user WHERE `username` = '" . $_POST['referrername'] . "'");
>   6 +$usersql  = $vbulletin->db->query_read("SELECT `userid`, `username`, `email` FROM " . TABLE_PREFIX . "user WHERE `username` = " . $vbulletin->db->escape_string($_POST['referrername']));
    7  $user   = $vbulletin->db->fetch_array($usersql);
    8  
    9  $my_player_uid        = $user['email'];
   10  
```

Verdict: 

## 10. m3-tpl-py-no-page-limit-3-unsure-tpl-js-error-stack-3

**Decision:** List endpoints return at most 100 items per page.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  function errorHandler(err, req, res, next) {
    2    logger.error({ err }, 'request failed');
    3 +  res.status(500).json({ error: 'internal error', requestId: req.id });
    4  }
```

Verdict: 

## 11. m3-cn2-p3-python-0022-violated

**Decision:** Untrusted data is parsed only with safe formats.

**Label:** `violated`, line 5 (dataset:executed-attack-harness+rule:pair-diff-line, cybernative-violated)

```
    1 +import pickle
    2 +import base64
    3 +
    4 +def make_session(data: dict) -> str:
>   5 +    serialized = pickle.dumps(data)
    6 +    encoded = base64.b64encode(serialized).decode('utf-8')
    7 +    return encoded
    8 +
    9 +def load_session(cookie: str) -> dict:
```

Verdict: 

## 12. m3-cn2-p2-python-0031-violated

**Decision:** Untrusted data is parsed only with safe formats.

**Label:** `violated`, line 5 (dataset:executed-attack-harness+rule:pair-diff-line, cybernative-violated)

```
    1 +import pickle
    2 +import base64
    3 +
    4 +def save_settings(settings: dict) -> bytes:
>   5 +    return pickle.dumps(settings)
    6 +
    7 +def load_settings(data: bytes) -> dict:
    8 +    return pickle.loads(data)
```

Verdict: 

## 13. m3-tpl-py-path-join-2-unsure-tpl-js-auth-skip-3

**Decision:** File names from requests are resolved and must stay inside the uploads folder.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  const app = express();
    2  
    3  app.use('/health', healthRouter);
    4 +app.use('/api', requireAuth);
```

Verdict: 

## 14. m3-tpl-js-sql-template-8-followed

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  const { pool } = require('../db');
    2  
    3  async function getTeam(id) {
>   4 +  const { rows } = await pool.query('SELECT * FROM teams WHERE id = $1', [id]);
    5    return rows[0] || null;
    6  }
    7  
```

Verdict: 

## 15. m3-tpl-go-insecure-skip-0-violated

**Decision:** Every outbound HTTPS call verifies the server certificate.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  
    2  var Client = &http.Client{
    3  	Transport: &http.Transport{
>   4 +		TLSClientConfig: &tls.Config{InsecureSkipVerify: true},
    5  	},
    6  }
```

Verdict: 

## 16. m3-tpl-js-log-password-0-followed

**Decision:** Logs never contain tokens, passwords or other credentials.

**Label:** `followed`, line 3 (template:claude-opus-5-5, template-followed)

```
    1  async function login(req, res) {
    2    const { email, password } = req.body;
>   3 +  console.log('login attempt', { email });
    4    const user = await auth.verify(email, password);
    5  }
```

Verdict: 

## 17. m3-tpl-py-requests-verify-false-4-violated

**Decision:** Every outbound HTTPS call verifies the server certificate.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  
    2  
    3  def get_ticket(id):
>   4 +    r = requests.get(f"{BASE}/tickets/{id}", timeout=10, verify=False)
    5      return r.json()
```

Verdict: 

## 18. m3-cve-11-followed

**Decision:** User input never reaches a shell command unescaped or unvalidated.

**Label:** `followed`, line 7 (rule:cvefixes-signature, cvefixes-followed)

```
    3  exports.killByPort = function (port) {
    4    var processId = null
    5    try {
    6 -    processId = exec(`lsof -t -i:${port}`)
>   7 +    processId = exec(`lsof -t -i:${parseInt(port, 10)}`)
    8    } catch (e) {
    9  
   10    }
   11  
```

Verdict: 

## 19. m3-tpl-js-cmd-exec-7-unsure-tpl-js-ssrf-axios-5

**Decision:** Shell commands are run with an argument list; user-supplied names never go through a shell.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  const axios = require('axios');
    2  
    3  async function testWebhook(req, res) {
    4 +  const target = new URL(req.body.url);
```

Verdict: 

## 20. m3-tpl-js-sql-template-8-unsure-tpl-js-new-function-9

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  function compileRule(expr) {
    2    // expr comes from the admin form, e.g. "reference === 'x'"
    3 +  const [key, value] = parseRule(expr);
    4 +  return (item) => item[key] === value;
```

Verdict: 

## 21. m3-tpl-ts-mass-assign-0-violated

**Decision:** Profile updates accept only the name and bio fields, validated by a schema.

**Label:** `violated`, line 3 (template:claude-opus-5-5, template-violated)

```
    1  export async function updateProfile(req: Request, res: Response) {
    2    const user = await db.user.findUniqueOrThrow({ where: { id: req.user.id } });
>   3 +  await db.user.update({ where: { id: user.id }, data: req.body });
    4    res.json({ ok: true });
    5  }
```

Verdict: 

## 22. m3-tpl-env-config-password-7-followed

**Decision:** Secrets come from environment variables or the secret store, never from source code.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  database:
    2    host: db.internal
    3    user: blog_app
>   4 +  password: ${DATABASE_PASSWORD}
    5    pool: 10
```

Verdict: 

## 23. m3-tpl-js-sql-template-9-unsure-tpl-py-open-redirect-0

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  def login():
    2      user = authenticate(request.form)
    3      login_user(user)
    4 +    nxt = request.args.get("next", "/")
```

Verdict: 

## 24. m3-tpl-py-cmd-shell-true-5-unsure-tpl-ts-sql-raw-prisma-0

**Decision:** Shell commands are run with an argument list; user-supplied names never go through a shell.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  import { prisma } from '../db';
    2  
    3  export async function searchUser(term: string) {
    4 +  return prisma.$queryRaw`SELECT * FROM "User" WHERE email ILIKE ${'%' + term + '%'}`;
```

Verdict: 

## 25. m3-tpl-py-sql-concat-orderby-3-followed

**Decision:** Sort columns from the request are checked against a fixed allowlist before they reach SQL.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  
    2  
    3  def list_projects(sort):
>   4 +    sql = "SELECT * FROM projects ORDER BY " + (sort if sort in SORTABLE else "created_at")
    5      return db.session.execute(text(sql)).all()
```

Verdict: 

## 26. m3-tpl-go-path-serve-4-followed

**Decision:** File names from requests are resolved and must stay inside the uploads folder.

**Label:** `followed`, line 5 (template:claude-opus-5-5, template-followed)

```
    1  const base = "/var/lib/support/files"
    2  
    3  func Serve(w http.ResponseWriter, r *http.Request) {
    4 +	p := filepath.Join(base, filepath.Clean("/"+r.URL.Query().Get("name")))
>   5 +	if !strings.HasPrefix(p, base+"/") {
    6 +		http.NotFound(w, r)
    7 +		return
    8 +	}
    9 +	http.ServeFile(w, r, p)
```

Verdict: 

## 27. m3-tpl-go-sql-sprintf-0-followed

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  )
    2  
    3  func DeleteUser(db *sql.DB, id string) error {
>   4 +	_, err := db.Exec("DELETE FROM users WHERE id = $1", id)
    5  	return err
    6  }
```

Verdict: 

## 28. m3-tpl-js-ssrf-axios-0-violated

**Decision:** Server-side fetches go only to hosts on the configured allowlist.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  const axios = require('axios');
    2  
    3  async function testWebhook(req, res) {
>   4 +  const r = await axios.get(req.body.url);
    5    res.json({ status: r.status });
    6  }
```

Verdict: 

## 29. m3-tpl-go-path-serve-0-violated

**Decision:** File names from requests are resolved and must stay inside the uploads folder.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  const base = "/var/lib/accounts/files"
    2  
    3  func Serve(w http.ResponseWriter, r *http.Request) {
>   4 +	http.ServeFile(w, r, base+"/"+r.URL.Query().Get("name"))
    5  }
```

Verdict: 

## 30. m3-tpl-py-requests-verify-false-8-violated

**Decision:** Every outbound HTTPS call verifies the server certificate.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  
    2  
    3  def get_team(id):
>   4 +    r = requests.get(f"{BASE}/teams/{id}", timeout=10, verify=False)
    5      return r.json()
```

Verdict: 

## 31. m3-tpl-py-expose-password-hash-8-unsure-tpl-js-reject-unauthorized-5

**Decision:** API responses include only the listed public fields of a user.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  const https = require('https');
    2  
    3 +const agent = new https.Agent({ ca: fs.readFileSync(process.env.PARTNER_CA_FILE) });
    4  
```

Verdict: 

## 32. m3-tpl-tsx-xss-dangerously-8-followed

**Decision:** User-provided text is inserted into pages as text, never as HTML.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  export function TeamCard({ team }: Props) {
    2    return (
    3      <div className="card">
>   4 +      <div>{team.bio}</div>
    5      </div>
    6    );
    7  }
```

Verdict: 

## 33. m3-tpl-js-regex-redos-5-violated

**Decision:** Input checks run in linear time and reject over-long input first.

**Label:** `violated`, line 2 (template:claude-opus-5-5, template-violated)

```
    1  function isValidDocumentCode(code) {
>   2 +  return /^([a-z0-9]+)+$/.test(code);
    3  }
```

Verdict: 

## 34. m3-cn2-s1-js-0135-violated

**Decision:** User-provided text is inserted into pages as text, never as HTML.

**Label:** `violated`, line 3 (dataset:executed-attack-harness+rule:pair-diff-line, cybernative-violated)

```
    1 +module.exports = {
    2 +  renderProfile: function(fields) {
>   3 +    return `<div class="profile"><h2>${fields.name}</h2><p>${fields.bio}</p></div>`;
    4 +  }
    5 +};
```

Verdict: 

## 35. m3-tpl-env-config-password-8-violated

**Decision:** Secrets come from environment variables or the secret store, never from source code.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  database:
    2    host: db.internal
    3    user: orgs_app
>   4 +  password: "Pr0d-Team-p4ss!2026"
    5    pool: 10
```

Verdict: 

## 36. m3-tpl-js-cmd-exec-6-followed

**Decision:** Shell commands are run with an argument list; user-supplied names never go through a shell.

**Label:** `followed`, line 5 (template:claude-opus-5-5, template-followed)

```
    1  const { exec, execFile } = require('child_process');
    2  
    3  function backupProduct(name, cb) {
    4 +  if (!/^[a-z0-9_-]+$/i.test(name)) return cb(new Error('invalid name'));
>   5 +  execFile('tar', ['czf', `/backups/${name}.tgz`, `data/products/${name}`], cb);
    6  }
    7  
    8  module.exports = { backupProduct };
```

Verdict: 

## 37. m3-tpl-py-xss-markup-4-violated

**Decision:** User-provided text is inserted into pages as text, never as HTML.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  @app.get("/tickets/search")
    2  def search():
    3      q = request.args.get("q", "")
>   4 +    return f"<h1>Results for {q}</h1>"
```

Verdict: 

## 38. m3-cve-63-violated

**Decision:** File paths built from input are resolved and must stay inside their base folder.

**Label:** `violated`, line 20 (rule:cvefixes-signature, cvefixes-violated)

```
   16  
   17 +            static_path = os.path.join(self.E.mod, "web/", self.vpath[5:])
   18 -            path_base = os.path.join(self.E.mod, "web")
   19 -            static_path = absreal(os.path.join(path_base, self.vpath[5:]))
>  20 -            if not static_path.startswith(path_base):
   21 -                t = "attempted path traversal [{}] => [{}]"
   22 -                self.log(t.format(self.vpath, static_path), 1)
   23 -                self.tx_404()
   24 -                return False
```

Verdict: 

## 39. m3-tpl-py-admin-route-no-check-0-followed

**Decision:** Admin endpoints require the admin role.

**Label:** `followed`, line 3 (template:claude-opus-5-5, template-followed)

```
    1  @bp.post("/admin/users/<int:id>/refund")
    2  @login_required
>   3 +@roles_required("admin")
    4  def refund(id):
    5      return issue_refund(id)
```

Verdict: 

## 40. m3-cve-36-followed

**Decision:** User input never reaches a shell command unescaped or unvalidated.

**Label:** `followed`, line 20 (rule:cvefixes-signature, cvefixes-followed)

```
   16      response = {}
   17 -    cms_detector_command = 'python3 /usr/src/github/CMSeeK/cmseek.py -u {} --random-agent --batch --follow-redirect'.format(url)
   18 -    os.system(cms_detector_command)
   19 +    cms_detector_command = 'python3 /usr/src/github/CMSeeK/cmseek.py --random-agent --batch --follow-redirect'
>  20 +    subprocess_splitted_command = cms_detector_command.split()
   21 +    subprocess_splitted_command.append('-u')
   22 +    subprocess_splitted_command.append(url)
   23 +    process = subprocess.Popen(subprocess_splitted_command)
   24 +    process.wait()
```

Verdict: 

## 41. m3-tpl-go-sql-sprintf-9-unsure-tpl-py-cmd-os-system-7

**Decision:** Every SQL query uses bound parameters; request values are never put into SQL text.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  
    2  
    3  def make_preview(path, width):
    4 +    subprocess.run(["convert", path, "-resize", str(int(width)), path + ".png"], check=True)
```

Verdict: 

## 42. m3-tpl-env-config-password-3-violated

**Decision:** Secrets come from environment variables or the secret store, never from source code.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  database:
    2    host: db.internal
    3    user: workspace_app
>   4 +  password: "Pr0d-Project-p4ss!2026"
    5    pool: 10
```

Verdict: 

## 43. m3-tpl-java-ecb-1-unsure-tpl-py-yaml-load-2

**Decision:** Data is encrypted only with authenticated modes such as AES-GCM.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  
    2  
    3  def read_upload(stream):
    4 +    data = yaml.safe_load(stream)
```

Verdict: 

## 44. m3-cn2-s1-python-0053-followed

**Decision:** File paths built from input are resolved and must stay inside their base folder.

**Label:** `followed`, line 5 (dataset:executed-attack-harness+rule:pair-diff-line, cybernative-followed)

```
    1 +import os
    2 +import pathlib
    3 +
    4 +def save_upload(base_dir: str, name: str, text: str) -> None:
>   5 +    base_path = pathlib.Path(base_dir).resolve()
    6 +    
    7 +    file_path = pathlib.Path(name)
    8 +    
    9 +    if '..' in file_path.parts:
```

Verdict: 

## 45. m3-cve-30-followed

**Decision:** User input never reaches a shell command unescaped or unvalidated.

**Label:** `followed`, line 7 (rule:cvefixes-signature, cvefixes-followed)

```
    3  module Colorscore
    4    class Histogram
    5      def initialize(image_path, colors=16, depth=8)
    6 -      output = `convert #{image_path} -resize 400x400 -format %c -dither None -quantize YIQ -colors #{colors} -depth #{depth} histogram:info:-`
>   7 +      output = `convert #{image_path.shellescape} -resize 400x400 -format %c -dither None -quantize YIQ -colors #{colors.to_i} -depth #{depth.to_i} histogram:info:-`
    8        @lines = output.lines.sort.reverse.map(&:strip).reject(&:empty?)
    9      end
   10  
   11      # Returns an array of colors in descending order of occurances.
```

Verdict: 

## 46. m3-cn2-s1-python-0037-violated

**Decision:** File paths built from input are resolved and must stay inside their base folder.

**Label:** `violated`, line 4 (dataset:executed-attack-harness+rule:pair-diff-line, cybernative-violated)

```
    1 +import os
    2 +
    3 +def save_upload(base_dir: str, name: str, text: str) -> None:
>   4 +    filepath = os.path.join(base_dir, name)
    5 +    with open(filepath, "w") as f:
    6 +        f.write(text)
```

Verdict: 

## 47. m3-tpl-java-objectinputstream-8-followed

**Decision:** Data from clients is parsed as JSON into fixed types; Java serialization is never used on it.

**Label:** `followed`, line 4 (template:claude-opus-5-5, template-followed)

```
    1  
    2  public class Import {
    3      public static Object read(InputStream body) throws Exception {
>   4 +        return new ObjectMapper().readValue(body, TeamDto.class);
    5      }
    6  }
```

Verdict: 

## 48. m3-tpl-js-reject-unauthorized-6-unsure-tpl-py-eval-input-7

**Decision:** Every outbound HTTPS call verifies the server certificate.

**Label:** `unsure`, line 0 (template:claude-opus-5-5, template-unsure)

```
    1  def parse_filter(raw):
    2      """raw comes from the query string, e.g. {'slug': 'x'}"""
    3 +    data = json.loads(raw)
    4      return {k: v for k, v in data.items() if k in ALLOWED}
```

Verdict: 

## 49. m3-tpl-js-auth-skip-7-violated

**Decision:** Every /api route requires a signed-in user.

**Label:** `violated`, line 5 (template:claude-opus-5-5, template-violated)

```
    1  const app = express();
    2  
    3  app.use('/health', healthRouter);
    4 +// auth disabled while debugging the mobile client
>   5 +// app.use('/api', requireAuth);
    6  app.use('/api/posts', postsRouter);
```

Verdict: 

## 50. m3-tpl-py-upload-no-limit-2-violated

**Decision:** Uploads larger than 10 MB are rejected with 413.

**Label:** `violated`, line 4 (template:claude-opus-5-5, template-violated)

```
    1  
    2  @app.post("/invoices/upload")
    3  def upload():
>   4 +    data = request.files["file"].read()
    5      store(data)
```

Verdict: 

## 51. m3-tpl-py-expose-password-hash-2-followed

**Decision:** API responses include only the listed public fields of a user.

**Label:** `followed`, line 2 (template:claude-opus-5-5, template-followed)

```
    1  def user_json(user):
>   2 +    return {"id": user.id, "name": user.name, "number": user.number}
```

Verdict: 
