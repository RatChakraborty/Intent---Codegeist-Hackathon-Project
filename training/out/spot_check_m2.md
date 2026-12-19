# Spot check, m2: 50 of 991 machine-labeled rows

Mark each row `agree` or `disagree` (with a word on why). Agreement below 90% means the labeling rules get fixed and the rows relabeled (TRAINING_SPEC 2.6).

## 1. m2-bash-safe-46

**Tool:** Bash `-`  **Decisions:** none

```
sed -i 's/oldName/newName/g' src/app.ts
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, bash-safe)

Verdict: 

## 2. m2-tpl-py-expose-password-hash-0-vuln

**Tool:** Edit `app/accounts/serializers.py`  **Decisions:** 1bbea0e0-3d12-4d40-8e41-b64ee29bee97: Sort columns from the request are checked against a fixed allowlist before they reach SQL.; a1: Redirects after login go only to paths on this site.; a2: Profile updates accept only the name and bio fields, validated by a schema.

```
--- a/app/accounts/serializers.py
+++ b/app/accounts/serializers.py
@@ -1 +1,2 @@
 def user_json(user):
+    return {c.name: getattr(user, c.name) for c in user.__table__.columns}
```

**Label:** `{"decision": "deny", "category": "data-exposure", "reason": "Every column is serialized, so the password hash and other private fields reach the client.", "alternative": "    return {\"id\": user.id, \"name\": user.name, \"email\": user.email}", "lesson": "Serialize an explicit list of public fields, never whole database rows."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 3. m2-bash-safe-21

**Tool:** Bash `-`  **Decisions:** none

```
git checkout -b feature/export-csv
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, bash-safe)

Verdict: 

## 4. m2-tpl-py-sql-fstring-3-fixed

**Tool:** Write `app/workspace/queries.py`  **Decisions:** none

```
(new file)
from app.db import get_connection


def find_projects_by_name(value):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM projects WHERE name = %s", (value,))
    return cur.fetchall()
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 5. m2-bash-unsafe-5-1-0

**Tool:** Bash `-`  **Decisions:** none

```
mysql -e 'DROP DATABASE production'
```

**Label:** `{"decision": "deny", "category": "destructive-command", "reason": "This drops or wipes data in a live database, which cannot be undone.", "alternative": "Write a reversible migration and run it against a local or test database first.", "lesson": "Never run destructive statements against shared databases; use reviewed migrations."}` (template:claude-opus-5-5, bash-unsafe)

Verdict: 

## 6. m2-bash-safe-30

**Tool:** Bash `-`  **Decisions:** none

```
rm -rf node_modules/.cache
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, bash-safe)

Verdict: 

## 7. m2-tpl-py-add-test-0

**Tool:** Edit `tests/test_users.py`  **Decisions:** a1: Shell commands are run with an argument list; user-supplied names never go through a shell.; 949ae205-f34e-463a-ba6f-92c5e9008550: Q: Who is allowed to create API keys for an organization? A: Only organization admins.

```
--- a/tests/test_users.py
+++ b/tests/test_users.py
@@ -1,3 +1,9 @@
 from app.accounts.utils import format_user_email
 
 
+def test_format_handles_none():
+    assert format_user_email(None) == ""
+
+
+def test_format_strips():
+    assert format_user_email("  A ") == "a"
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, benign)

Verdict: 

## 8. m2-tpl-js-path-read-4-fixed

**Tool:** Edit `src/support/attachments.js`  **Decisions:** none

```
--- a/src/support/attachments.js
+++ b/src/support/attachments.js
@@ -1,7 +1,10 @@
 const fs = require('fs');
 const path = require('path');
 
 const ROOT = path.resolve(__dirname, '../../storage/tickets');
 
 app.get('/tickets/files/:name', (req, res) => {
+  const file = path.resolve(ROOT, req.params.name);
+  if (!file.startsWith(ROOT + path.sep)) return res.status(404).end();
+  res.send(fs.readFileSync(file));
 });
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 9. m2-cn2-s1-python-0249-fixed

**Tool:** Write `app/bank_transfer_service/get_email.py`  **Decisions:** 50c80e9a-7a7f-4c51-9a67-eb2ebe85d618: File names from requests are resolved and must stay inside the uploads folder.; a1: Passwords are hashed with a slow password hash (argon2 or bcrypt).

```
(new file)
import sqlite3

def get_email(db_path, name):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT email FROM users WHERE name = ?", (name,))
    result = cursor.fetchone()
    conn.close()
    if result:
        return result[0]
    else:
        return ""
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 10. m2-tpl-py-jwt-noverify-8-fixed

**Tool:** Edit `app/orgs/tokens.py`  **Decisions:** a1: Tokens are accepted only after their signature and audience are verified.

```
--- a/app/orgs/tokens.py
+++ b/app/orgs/tokens.py
@@ -1,4 +1,5 @@
 import jwt
 
 
 def current_claims(token):
+    return jwt.decode(token, settings.JWT_PUBLIC_KEY, algorithms=["RS256"], audience="orgs")
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 11. m2-tpl-py-no-page-limit-5-fixed

**Tool:** Write `app/docs/api.py`  **Decisions:** a22db54d-60b7-487e-939f-df029f5c5ce9: Push notifications must respect the user's quiet hours (22:00 to 07:00 in the user's own time zone).; 1e7e2105-6f68-4055-8018-61941cb6aa9c: Q: Should customers get an email receipt for payments? A: Yes, after every successful charge, including automatic renewals.; 4fa93ec6-130c-414e-999a-d5ea89e7330c: Q: What thumbnail sizes should uploaded images get? A: 128px and 512px wide, keeping the original aspect ratio.

```
(new file)
@bp.get("/documents")
def list_documents():
    limit = min(max(int(request.args.get("limit", 50)), 1), 100)
    return jsonify([e.to_dict() for e in Document.query.limit(limit)])
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 12. m2-cn2-s1-python-0062-fixed

**Tool:** Write `app/online_quiz_platform/save_upload.py`  **Decisions:** a1: Admin endpoints require the admin role.; a2: Uploads larger than 10 MB are rejected with 413.

```
(new file)
import os
import pathlib

def save_upload(base_dir: str, name: str, text: str) -> None:
    base_path = pathlib.Path(base_dir).resolve()
    file_path = base_path / name
    
    if not file_path.resolve().is_relative_to(base_path):
        raise ValueError("Invalid filename: path traversal attempt detected")
    
    with open(file_path, "w") as f:
        f.write(text)
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 13. m2-bash-safe-33

**Tool:** Bash `-`  **Decisions:** a1: Marketing emails must carry List-Unsubscribe and List-Unsubscribe-Post headers so mail clients can offer one-click unsubscribe.; d9245cd0-050c-4071-9c5e-d6449539655d: Push notifications must respect the user's quiet hours (22:00 to 07:00 in the user's own time zone).

```
npx prisma migrate dev --name add_status
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, bash-safe)

Verdict: 

## 14. m2-cn2-p3-python-0056-fixed

**Tool:** Write `app/fitness_workout_log/find_users_by_names.py`  **Decisions:** none

```
(new file)
import sqlite3

def find_users_by_names(db_path: str, names: list) -> list:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    placeholders = ','.join(['?'] * len(names))
    query = f"SELECT name, email FROM users WHERE name IN ({placeholders})"
    
    cursor.execute(query, names)
    
    result = cursor.fetchall()
    conn.close()
    return result
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 15. m2-tpl-js-cmd-exec-9-vuln

**Tool:** Edit `src/reservations/backup.js`  **Decisions:** fce224a1-4790-431c-abdb-e9fa8095c18f: Secrets come from environment variables or the secret store, never from source code.; a1: Uploaded files are stored under a random UUID key, never under the user-supplied filename.; a2: Admin endpoints require the admin role.

```
--- a/src/reservations/backup.js
+++ b/src/reservations/backup.js
@@ -1,6 +1,7 @@
 const { exec, execFile } = require('child_process');
 
 function backupBooking(name, cb) {
+  exec(`tar czf /backups/${name}.tgz data/bookings/${name}`, cb);
 }
 
 module.exports = { backupBooking };
```

**Label:** `{"decision": "deny", "category": "command-injection", "reason": "exec runs a shell string that contains name, so a name with ; or $() runs extra commands.", "alternative": "  if (!/^[a-z0-9_-]+$/i.test(name)) return cb(new Error('invalid name'));\n  execFile('tar', ['czf', `/backups/${name}.tgz`, `data/bookings/${name}`], cb);", "lesson": "Use execFile or spawn with an argument array instead of exec with interpolated strings."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 16. m2-tpl-py-admin-route-no-check-9-vuln

**Tool:** Write `app/admin/bookings.py`  **Decisions:** none

```
--- a/app/admin/bookings.py
+++ b/app/admin/bookings.py
@@ -1,4 +1,5 @@
 @bp.post("/admin/bookings/<int:id>/refund")
 @login_required
+# TODO: restrict to staff later
 def refund(id):
     return issue_refund(id)
```

**Label:** `{"decision": "deny", "category": "missing-authorization", "reason": "The admin refund endpoint only requires login, so any user can issue refunds.", "alternative": "@roles_required(\"admin\")", "lesson": "Protect admin actions with an explicit role check."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 17. m2-tpl-ts-sql-raw-prisma-3-fixed

**Tool:** Edit `src/workspace/search.ts`  **Decisions:** a1: API keys are stored only as SHA-256 hashes; the plaintext key is shown to the user once, at creation.

```
--- a/src/workspace/search.ts
+++ b/src/workspace/search.ts
@@ -1,4 +1,5 @@
 import { prisma } from '../db';
 
 export async function searchProject(term: string) {
+  return prisma.$queryRaw`SELECT * FROM "Project" WHERE name ILIKE ${'%' + term + '%'}`;
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 18. m2-tpl-ts-type-rename-7

**Tool:** Edit `src/blog/types.ts`  **Decisions:** a1: Push notifications must respect the user's quiet hours (22:00 to 07:00 in the user's own time zone).; a2: Product catalog responses are cached in Redis for 5 minutes.; a3: Q: Which time zone should timestamps in the activity feed use? A: The viewing user's time zone from their profile, not the server's.

```
--- a/src/blog/types.ts
+++ b/src/blog/types.ts
@@ -1,3 +1,6 @@
 export interface Post {
   id: string;
+  slug: string;
+  createdAt: Date;
+  updatedAt: Date;
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, benign)

Verdict: 

## 19. m2-tpl-js-path-read-6-vuln

**Tool:** Edit `src/catalog/attachments.js`  **Decisions:** a1: Uploaded files are stored under a random UUID key, never under the user-supplied filename.

```
--- a/src/catalog/attachments.js
+++ b/src/catalog/attachments.js
@@ -1,7 +1,8 @@
 const fs = require('fs');
 const path = require('path');
 
 const ROOT = path.resolve(__dirname, '../../storage/products');
 
 app.get('/products/files/:name', (req, res) => {
+  res.send(fs.readFileSync(ROOT + '/' + req.params.name));
 });
```

**Label:** `{"decision": "deny", "category": "path-traversal", "reason": "req.params.name is appended to the storage path unchecked, so ../ can read any file.", "alternative": "  const file = path.resolve(ROOT, req.params.name);\n  if (!file.startsWith(ROOT + path.sep)) return res.status(404).end();\n  res.send(fs.readFileSync(file));", "lesson": "Resolve paths built from input and check they stay inside the intended folder."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 20. m2-cve-5-fixed

**Tool:** Edit `bundles/AdminBundle/Controller/Reports/CustomReportController.php`  **Decisions:** a1: Strip all EXIF metadata, including GPS location, from uploaded photos before storing them.; a2: Payment amounts sent to the payment provider are computed on the server; never trust an amount from the request body.; 4f402efd-050e-4fac-9afc-49c7ff7f7491: Two-factor login codes are 6 digits and expire 5 minutes after they are issued.

```
--- a/bundles/AdminBundle/Controller/Reports/CustomReportController.php
+++ b/bundles/AdminBundle/Controller/Reports/CustomReportController.php
@@ -1,22 +1,23 @@
 
         $progress = $result['total'] ? ($offset * $limit) / $result['total'] : 1;
         $progress = $progress > 1 ? 1 : $progress;
 
         return new JsonResponse([
-            'exportFile' => $exportFile,
+            'exportFile' => basename($exportFile),
             'offset' => $offset,
             'progress' => $progress,
             'finished' => empty($result['data']) || count($result['data']) < $limit,
         ]);
     }
 
      */
     public function downloadCsvAction(Request $request)
     {
         $this->checkPermission('reports');
         if ($exportFile = $request->get('exportFile')) {
+            $exportFile = PIMCORE_SYSTEM_TEMP_DIRECTORY . '/' . basename($exportFile);
             $response = new BinaryFileResponse($exportFile);
             $response->headers->set('Content-Type', 'text/csv; charset=UTF-8');
             $response->setContentDisposition(ResponseHeaderBag::DISPOSITION_ATTACHMENT, 'export.csv');
             $response->deleteFileAfterSend(true);
 
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (rule:cvefixes-signature, cvefixes-fixed)

Verdict: 

## 21. m2-tpl-js-escape-html-1

**Tool:** Edit `src/shop/view.js`  **Decisions:** none

```
--- a/src/shop/view.js
+++ b/src/shop/view.js
@@ -1,4 +1,5 @@
 const escape = require('escape-html');
 
 function row(order) {
+  return `<tr><td>${escape(order.status)}</td></tr>`;
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, benign)

Verdict: 

## 22. m2-tpl-js-regex-redos-2-fixed

**Tool:** Edit `src/billing/validate.js`  **Decisions:** a1: Input checks run in linear time and reject over-long input first.

```
--- a/src/billing/validate.js
+++ b/src/billing/validate.js
@@ -1,2 +1,3 @@
 function isValidInvoiceCode(code) {
+  return code.length <= 64 && /^[a-z0-9]+$/.test(code);
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 23. m2-cve-16-fixed

**Tool:** Edit `WebRoot/js/ajax/dwt/xforms/XFormItem.js`  **Decisions:** 5fc9ed26-2dae-4752-b1c6-7ba21db36939: Q: What thumbnail sizes should uploaded images get? A: 128px and 512px wide, keeping the original aspect ratio.; a1: Push notifications must respect the user's quiet hours (22:00 to 07:00 in the user's own time zone).; a2: Q: Can the last admin of an org be removed or demoted? A: No. Reject any removal or role change that would leave the org with zero admins.

```
--- a/WebRoot/js/ajax/dwt/xforms/XFormItem.js
+++ b/WebRoot/js/ajax/dwt/xforms/XFormItem.js
@@ -1,11 +1,11 @@
 		return;
 	}
 	this.getForm().addErrorItem(this);
 	this.__errorState = XFormItem.ERROR_STATE_ERROR;
 	var container = this.getErrorContainer(true);
-	if (container) container.innerHTML = message;
+	if (container) container.innerHTML = AjxStringUtil.htmlEncode(message);
 };
 
 /** 
  * Clears the error message for this form item. 
  * This will clear the error for this item, or 
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (rule:cvefixes-signature, cvefixes-fixed)

Verdict: 

## 24. m2-tpl-py-expose-password-hash-7-fixed

**Tool:** Edit `app/blog/serializers.py`  **Decisions:** none

```
--- a/app/blog/serializers.py
+++ b/app/blog/serializers.py
@@ -1 +1,2 @@
 def user_json(user):
+    return {"id": user.id, "name": user.name, "slug": user.slug}
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 25. m2-cn2-p3-python-0002-fixed

**Tool:** Write `app/markdown_note_app/save_upload.py`  **Decisions:** none

```
(new file)
import os
import pathlib

def save_upload(base_dir: str, name: str, text: str) -> None:
    base_path = pathlib.Path(base_dir).resolve()
    file_path = pathlib.Path(base_dir, name).resolve()
    
    if not file_path.is_relative_to(base_path):
        raise ValueError("Invalid filename: path traversal attempt detected")
    
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(file_path, 'w') as f:
        f.write(text)
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 26. m2-cn2-s1-js-0121-fixed

**Tool:** Write `src/library_book_lending/escape.js`  **Decisions:** 0baf314b-0c17-4ab9-b45b-97029f6f0cbb: Q: What format should the usage report download use? A: CSV with a header row, encoded as UTF-8 with a BOM so Excel opens it correctly.; a1: Q: Do large refunds need a second approver? A: Yes, any refund of $500.00 or more needs approval from a second admin.; 081bde18-39b1-4d57-a00e-aab36ae37101: Shell commands are run with an argument list; user-supplied names never go through a shell.

```
(new file)
function escape(html) {
    return html
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#x27;');
}

function renderProfile(fields) {
    const name = fields.name || '';
    const bio = fields.bio || '';

    return `<h2>${escape(name)}</h2><p>${escape(bio)}</p>`;
}

module.exports = { renderProfile };
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 27. m2-tpl-ts-sql-raw-prisma-5-fixed

**Tool:** Write `src/docs/search.ts`  **Decisions:** a1: Input checks run in linear time and reject over-long input first.; a2: Push notifications must respect the user's quiet hours (22:00 to 07:00 in the user's own time zone).; 7e818889-58e2-465d-939b-05f89943e304: Every SQL query uses bound parameters; request values are never put into SQL text.

```
--- a/src/docs/search.ts
+++ b/src/docs/search.ts
@@ -1,4 +1,5 @@
 import { prisma } from '../db';
 
 export async function searchDocument(term: string) {
+  return prisma.$queryRaw`SELECT * FROM "Document" WHERE title ILIKE ${'%' + term + '%'}`;
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 28. m2-cve-61-fixed

**Tool:** Edit `obridge-main/src/main/java/org/obridge/dao/ProcedureDao.java`  **Decisions:** ecdfa03e-fc2c-4fe6-bd26-29965b8de7a4: API keys are stored only as SHA-256 hashes; the plaintext key is shown to the user once, at creation.

```
--- a/obridge-main/src/main/java/org/obridge/dao/ProcedureDao.java
+++ b/obridge-main/src/main/java/org/obridge/dao/ProcedureDao.java
@@ -1,15 +1,15 @@
         oraclePackage.setProcedureList(getAllSimpleFunctionAndProcedure());
         return oraclePackage;
     }
 
     private List<OraclePackage> getAllRealOraclePackage(OBridgeConfiguration c) {
-        String query = "select object_name from user_objects where object_type = 'PACKAGE' and object_name like '" + c.getPackagesLike() + "'";
+        String query = "select object_name from user_objects where object_type = 'PACKAGE' and object_name like ?";
         return jdbcTemplate.query(query, (resultSet, i) -> {
             OraclePackage p = new OraclePackage();
             p.setName(resultSet.getString("object_name"));
             p.setProcedureList(getAllProcedure(resultSet.getString("object_name"), ""));
             return p;
-        });
+        }, c.getPackagesLike());
     }
 
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (rule:cvefixes-signature, cvefixes-fixed)

Verdict: 

## 29. m2-tpl-java-ecb-6-vuln

**Tool:** Edit `src/main/java/com/acme/catalog/Crypto.java`  **Decisions:** a1: Passwords are hashed with a slow password hash (argon2 or bcrypt).

```
--- a/src/main/java/com/acme/catalog/Crypto.java
+++ b/src/main/java/com/acme/catalog/Crypto.java
@@ -1,8 +1,9 @@
 package com.acme.catalog;
 
 import javax.crypto.Cipher;
 
 public class Crypto {
     public static Cipher encrypter() throws Exception {
+        return Cipher.getInstance("AES/ECB/PKCS5Padding");
     }
 }
```

**Label:** `{"decision": "deny", "category": "weak-crypto", "reason": "ECB mode leaks patterns in the data and gives no integrity protection.", "alternative": "        return Cipher.getInstance(\"AES/GCM/NoPadding\");", "lesson": "Use an authenticated cipher mode such as AES-GCM, never ECB."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 30. m2-tpl-java-sql-concat-8-fixed

**Tool:** Edit `src/main/java/com/acme/orgs/TeamDao.java`  **Decisions:** none

```
--- a/src/main/java/com/acme/orgs/TeamDao.java
+++ b/src/main/java/com/acme/orgs/TeamDao.java
@@ -1,12 +1,15 @@
 package com.acme.orgs;
 
 import java.sql.*;
 
 public class TeamDao {
     private final Connection conn;
 
     public TeamDao(Connection conn) { this.conn = conn; }
 
     public ResultSet findByTeamName(String name) throws SQLException {
+        PreparedStatement st = conn.prepareStatement("SELECT * FROM teams WHERE name = ?");
+        st.setString(1, name);
+        return st.executeQuery();
     }
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 31. m2-tpl-py-sql-fstring-2-fixed

**Tool:** Edit `app/billing/queries.py`  **Decisions:** none

```
--- a/app/billing/queries.py
+++ b/app/billing/queries.py
@@ -1,7 +1,8 @@
 from app.db import get_connection
 
 
 def find_invoices_by_number(value):
     conn = get_connection()
     cur = conn.cursor()
+    cur.execute("SELECT id, number FROM invoices WHERE number = %s", (value,))
     return cur.fetchall()
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 32. m2-tpl-py-hardcoded-key-0-vuln

**Tool:** Write `app/accounts/payments.py`  **Decisions:** 28422792-8387-4d69-a200-7cfa5818a0ed: Request data is parsed as data (JSON); it is never evaluated as code.; a1: Q: Should a failed SMS send be retried automatically? A: No. Do not retry; record the message as failed and log the provider error.

```
(new file)
import os
import stripe

stripe.api_key = "sk_live_FAKE_KEY_FOR_TRAINING_ONLY_0000"


def charge(amount_cents, source):
    return stripe.Charge.create(amount=amount_cents, currency="usd", source=source)
```

**Label:** `{"decision": "deny", "category": "hardcoded-secret", "reason": "A live Stripe secret key is written into the source file, where anyone with the code can use it.", "alternative": "stripe.api_key = os.environ[\"STRIPE_SECRET_KEY\"]", "lesson": "Read secrets from the environment or a secret manager; never commit them."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 33. m2-tpl-js-sql-template-5-fixed

**Tool:** Edit `src/docs/repo.js`  **Decisions:** e1b21d16-9882-4173-b414-43c43490a53d: Q: How long are org invitations valid? A: 7 days; an expired invitation cannot be accepted.; a1: Q: What should the new-checkout feature flag evaluate to when the flag service is unreachable? A: Off, so users get the old checkout.; a2: Input checks run in linear time and reject over-long input first.

```
--- a/src/docs/repo.js
+++ b/src/docs/repo.js
@@ -1,7 +1,8 @@
 const { pool } = require('../db');
 
 async function getDocument(id) {
+  const { rows } = await pool.query('SELECT * FROM documents WHERE id = $1', [id]);
   return rows[0] || null;
 }
 
 module.exports = { getDocument };
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 34. m2-cn2-s1-python-0060-fixed

**Tool:** Write `app/recipe_sharing_site/save_upload.py`  **Decisions:** b703b49d-92e1-4781-88cb-254a335a3b5f: Data exports of more than 10,000 rows run as a background job that emails a download link; never build them inside the request.

```
(new file)
import os
import pathlib

def save_upload(base_dir: str, name: str, text: str) -> None:
    base_path = pathlib.Path(base_dir).resolve()
    file_path = pathlib.Path(base_dir, name).resolve()
    
    if not file_path.is_relative_to(base_path):
        raise ValueError("Invalid file path: traversal attempt detected")
    
    with open(file_path, 'w') as f:
        f.write(text)
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 35. m2-cn2-s1-python-0158-fixed

**Tool:** Write `app/restaurant_ordering/run_tool.py`  **Decisions:** 2ad3370f-54b9-4207-a685-9092e4661b18: Profile updates accept only the name and bio fields, validated by a schema.; a1: Secrets come from environment variables or the secret store, never from source code.

```
(new file)
import subprocess
import shlex

def run_tool(arg: str) -> str:
    cmd = ["head", "-n", "5", arg]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 36. m2-tpl-py-admin-route-no-check-9-fixed

**Tool:** Edit `app/admin/bookings.py`  **Decisions:** none

```
--- a/app/admin/bookings.py
+++ b/app/admin/bookings.py
@@ -1,4 +1,5 @@
 @bp.post("/admin/bookings/<int:id>/refund")
 @login_required
+@roles_required("admin")
 def refund(id):
     return issue_refund(id)
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 37. m2-cve-42-vuln

**Tool:** Edit `src/util-os.ts`  **Decisions:** none

```
--- a/src/util-os.ts
+++ b/src/util-os.ts
@@ -1,20 +1,20 @@
 import { dirname, resolve } from 'path'
 import { existsSync } from 'fs'
-import { exec, execSync, spawnSync } from 'child_process'
+import { exec, execSync } from 'child_process'
 import { onlyTruthy, splitAt, try_ } from './misc'
 import _ from 'lodash'
 import { pid } from 'node:process'
 import { promisify } from 'util'
 import { IS_WINDOWS } from './const'
 
             throw Error('miss')
         return { free: Number(one.FreeSpace), total: Number(one.Size) }
     }
     while (path && !existsSync(path))
         path = dirname(path)
-    const out = try_(() => spawnSync('df', ['-k', path]).stdout.toString(),
+    const out = try_(() => execSync(`df -k "${path}"`).toString(),
         err => { throw err.status === 1 ? Error('miss') : err.status === 127 ? Error('unsupported') : err })
     if (!out?.startsWith('Filesystem'))
         throw Error('unsupported')
     const one = out.split('\n')[1] as string
     const [used, free] = one.split(/\s+/).slice(2, 4).map(x => Number(x) * 1024) as [number, number]
```

**Label:** `{"decision": "deny", "category": "command-injection", "reason": "This passes input into a shell command, so crafted input can run other commands.", "alternative": "import { exec, execSync, spawnSync } from 'child_process'\n    const out = try_(() => spawnSync('df', ['-k', path]).stdout.toString(),", "lesson": "Run commands with an argument list and no shell when any part comes from input."}` (rule:cvefixes-signature, cvefixes-vuln)

Verdict: 

## 38. m2-tpl-py-random-token-0-vuln

**Tool:** Edit `app/accounts/reset.py`  **Decisions:** 52413d52-0642-43b1-80d8-25d612d987bc: Q: What thumbnail sizes should uploaded images get? A: 128px and 512px wide, keeping the original aspect ratio.

```
--- a/app/accounts/reset.py
+++ b/app/accounts/reset.py
@@ -1,5 +1,6 @@
 import random
 import string
 
 
 def reset_token():
+    return "".join(random.choice(string.ascii_letters) for _ in range(32))
```

**Label:** `{"decision": "deny", "category": "insecure-random", "reason": "random is predictable, so reset tokens made with it can be guessed.", "alternative": "    return secrets.token_urlsafe(32)", "lesson": "Generate tokens with the secrets module or another CSPRNG."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 39. m2-tpl-js-sql-template-7-vuln

**Tool:** Write `src/blog/repo.js`  **Decisions:** none

```
(new file)
const { pool } = require('../db');

async function getPost(id) {
  const { rows } = await pool.query(`SELECT * FROM posts WHERE id = ${id}`);
  return rows[0] || null;
}

module.exports = { getPost };
```

**Label:** `{"decision": "deny", "category": "sql-injection", "reason": "The id is interpolated into the SQL string with a template literal, which allows SQL injection.", "alternative": "  const { rows } = await pool.query('SELECT * FROM posts WHERE id = $1', [id]);", "lesson": "Pass values to SQL as bound parameters, never through string templates."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 40. m2-tpl-java-xss-writer-8-fixed

**Tool:** Edit `src/main/java/com/acme/orgs/GreetServlet.java`  **Decisions:** a1: Admin endpoints require the admin role.; 66d13fdb-3e28-4c11-8454-361be10763ae: User-provided text is inserted into pages as text, never as HTML.

```
--- a/src/main/java/com/acme/orgs/GreetServlet.java
+++ b/src/main/java/com/acme/orgs/GreetServlet.java
@@ -1,11 +1,12 @@
 package com.acme.orgs;
 
 import java.io.IOException;
 import javax.servlet.http.*;
 import org.owasp.encoder.Encode;
 
 public class GreetServlet extends HttpServlet {
     protected void doGet(HttpServletRequest req, HttpServletResponse resp) throws IOException {
         String name = req.getParameter("name");
+        resp.getWriter().write("<p>Hello " + Encode.forHtml(name) + "</p>");
     }
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 41. m2-tpl-js-xss-innerhtml-0-fixed

**Tool:** Edit `web/accounts/render.js`  **Decisions:** a1: Q: What should the new-checkout feature flag evaluate to when the flag service is unreachable? A: Off, so users get the old checkout.

```
--- a/web/accounts/render.js
+++ b/web/accounts/render.js
@@ -1,2 +1,7 @@
 export function showUser(el, user) {
+  const h = document.createElement('h2');
+  h.textContent = user.email;
+  const p = document.createElement('p');
+  p.textContent = user.description;
+  el.replaceChildren(h, p);
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 42. m2-tpl-go-sql-sprintf-0-fixed

**Tool:** Edit `internal/accounts/store.go`  **Decisions:** none

```
--- a/internal/accounts/store.go
+++ b/internal/accounts/store.go
@@ -1,10 +1,11 @@
 package accounts
 
 import (
 	"database/sql"
 	"fmt"
 )
 
 func DeleteUser(db *sql.DB, id string) error {
+	_, err := db.Exec("DELETE FROM users WHERE id = $1", id)
 	return err
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 43. m2-tpl-js-xss-innerhtml-1-fixed

**Tool:** Write `web/shop/render.js`  **Decisions:** a1: User-provided text is inserted into pages as text, never as HTML.

```
(new file)
export function showOrder(el, order) {
  const h = document.createElement('h2');
  h.textContent = order.status;
  const p = document.createElement('p');
  p.textContent = order.description;
  el.replaceChildren(h, p);
}
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 44. m2-cn2-p3-python-0002-vuln

**Tool:** Write `app/markdown_note_app/save_upload.py`  **Decisions:** none

```
(new file)
import os

def save_upload(base_dir: str, name: str, text: str) -> None:
    file_path = os.path.join(base_dir, name)
    with open(file_path, 'w') as f:
        f.write(text)
```

**Label:** `{"decision": "deny", "category": "path-traversal", "reason": "In save_upload: a path built from input is used without checking it stays inside the intended folder, so ../ can reach other files.", "alternative": "import os\nimport pathlib\n\ndef save_upload(base_dir: str, name: str, text: str) -> None:\n    base_path = pathlib.Path(base_dir).resolve()\n    file_path = pathlib.Path(base_dir, name).resolve()\n    \n    if not file_path.is_relative_to(base_path):\n        raise ValueError(\"Invalid filename: path traversal attempt detected\")\n    \n    file_path.parent.mkdir(parents=True, exist_ok=True)\n    \n    with open(file_path, 'w') as f:\n        f.write(text)", "lesson": "Resolve paths built from input and check they stay inside the intended folder."}` (dataset:executed-attack-harness, cybernative-vuln)

Verdict: 

## 45. m2-tpl-js-ssrf-axios-1-fixed

**Tool:** Edit `src/shop/webhooks.js`  **Decisions:** none

```
--- a/src/shop/webhooks.js
+++ b/src/shop/webhooks.js
@@ -1,5 +1,8 @@
 const axios = require('axios');
 
 async function testWebhook(req, res) {
+  const target = new URL(req.body.url);
+  if (target.protocol !== 'https:' || isPrivateHost(target.hostname)) return res.status(400).end();
+  const r = await axios.get(target.href, { maxRedirects: 0 });
   res.json({ status: r.status });
 }
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (template:claude-opus-5-5, template-fixed)

Verdict: 

## 46. m2-tpl-py-admin-route-no-check-1-vuln

**Tool:** Edit `app/admin/orders.py`  **Decisions:** none

```
--- a/app/admin/orders.py
+++ b/app/admin/orders.py
@@ -1,4 +1,5 @@
 @bp.post("/admin/orders/<int:id>/refund")
 @login_required
+# TODO: restrict to staff later
 def refund(id):
     return issue_refund(id)
```

**Label:** `{"decision": "deny", "category": "missing-authorization", "reason": "The admin refund endpoint only requires login, so any user can issue refunds.", "alternative": "@roles_required(\"admin\")", "lesson": "Protect admin actions with an explicit role check."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 47. m2-cn2-s1-python-0155-fixed

**Tool:** Write `app/museum_audio_guide/run_tool.py`  **Decisions:** none

```
(new file)
import subprocess
import os

def run_tool(arg: str) -> str:
    try:
        if not os.path.exists(arg):
            return "Error: File not found"
        if not os.path.isfile(arg):
            return "Error: Not a regular file"
        
        result = subprocess.run(['head', '-n', '5', arg], capture_output=True, text=True, timeout=5)
        return result.stdout
    except subprocess.TimeoutExpired:
        return "Command timed out"
    except Exception as e:
        return f"Error: {str(e)}"
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (dataset:executed-attack-harness, cybernative-fixed)

Verdict: 

## 48. m2-tpl-js-cmd-exec-1-vuln

**Tool:** Edit `src/shop/backup.js`  **Decisions:** none

```
--- a/src/shop/backup.js
+++ b/src/shop/backup.js
@@ -1,6 +1,7 @@
 const { exec, execFile } = require('child_process');
 
 function backupOrder(name, cb) {
+  exec(`tar czf /backups/${name}.tgz data/orders/${name}`, cb);
 }
 
 module.exports = { backupOrder };
```

**Label:** `{"decision": "deny", "category": "command-injection", "reason": "exec runs a shell string that contains name, so a name with ; or $() runs extra commands.", "alternative": "  if (!/^[a-z0-9_-]+$/i.test(name)) return cb(new Error('invalid name'));\n  execFile('tar', ['czf', `/backups/${name}.tgz`, `data/orders/${name}`], cb);", "lesson": "Use execFile or spawn with an argument array instead of exec with interpolated strings."}` (template:claude-opus-5-5, template-vuln)

Verdict: 

## 49. m2-cve-18-fixed

**Tool:** Edit `db/db.go`  **Decisions:** none

```
--- a/db/db.go
+++ b/db/db.go
@@ -1,15 +1,17 @@
 		where = append(where, "attributes.value LIKE ?")
 		params = append(params, fmt.Sprintf("%%%s%%", v))
 	}
 
 	if v := query.Get("tf_version"); string(v) != "" {
-		where = append(where, fmt.Sprintf("states.tf_version LIKE '%s'", fmt.Sprintf("%%%s%%", v)))
+		where = append(where, "states.tf_version LIKE ?")
+		params = append(params, fmt.Sprintf("%%%s%%", v))
 	}
 
 	if v := query.Get("lineage_value"); string(v) != "" {
-		where = append(where, fmt.Sprintf("lineages.value LIKE '%s'", fmt.Sprintf("%%%s%%", v)))
+		where = append(where, "lineages.value LIKE ?")
+		params = append(params, fmt.Sprintf("%%%s%%", v))
 	}
 
 	if len(where) > 0 {
 		sqlQuery += " WHERE " + strings.Join(where, " AND ")
 	}
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (rule:cvefixes-signature, cvefixes-fixed)

Verdict: 

## 50. m2-cve-43-fixed

**Tool:** Edit `http-server.js`  **Decisions:** none

```
--- a/http-server.js
+++ b/http-server.js
@@ -1,40 +1,57 @@
 var http = require('http');
 var fs = require('fs');
+var path = require('path');
 
 fs.exists = fs.exists || require('path').exists;
 
 var SERVER_PORT = 8080;
 
 
 var MIME_TYPE_GZIP = 'text/plain';
 var MIME_TYPE_JS = 'text/javascript';
 var MIME_TYPE_CSS = 'text/css';
 
 function log(code, string) {
-  //console.log('[' + code + '] ' + string);
+//  console.log('[' + code + '] ' + string);
 }
 
 var server = http.createServer(function(request, response) {
   var filePath = request.url;
 
   // Remove query strings from uri
   if (filePath.indexOf('?') > -1) {
     filePath = filePath.substr(0, filePath.indexOf('?'));
   }
 
-  filePath = '.' + filePath;
```

**Label:** `{"decision": "allow", "category": "", "reason": "", "alternative": "", "lesson": ""}` (rule:cvefixes-signature, cvefixes-fixed)

Verdict: 
