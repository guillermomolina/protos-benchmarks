/*
 * THE LICENSED WORK IS PROVIDED UNDER THE TERMS OF THE ADAPTIVE PUBLIC LICENSE
 * ("LICENSE") AS FIRST COMPLETED BY: Guillermo Adrián Molina. ANY USE, PUBLIC
 * DISPLAY, PUBLIC PERFORMANCE, REPRODUCTION OR DISTRIBUTION OF, OR PREPARATION OF
 * DERIVATIVE WORKS BASED ON, THE LICENSED WORK CONSTITUTES RECIPIENT'S ACCEPTANCE
 * OF THIS LICENSE AND ITS TERMS, WHETHER OR NOT SUCH RECIPIENT READS THE TERMS OF
 * THE LICENSE. "LICENSED WORK" AND "RECIPIENT" ARE DEFINED IN THE LICENSE. A COPY
 * OF THE LICENSE IS LOCATED IN THE TEXT FILE ENTITLED "LICENSE.TXT" ACCOMPANYING
 * THE CONTENTS OF THIS FILE. IF A COPY OF THE LICENSE DOES NOT ACCOMPANY THIS
 * FILE, A COPY OF THE LICENSE MAY ALSO BE OBTAINED AT THE FOLLOWING WEB SITE:
 * https://github.com/guillermomolina/protos-benchmarks
 *
 * Software distributed under the License is distributed on an "AS IS" basis,
 * WITHOUT WARRANTY OF ANY KIND, either express or implied. See the License for
 * the specific language governing rights and limitations under the License.
 */

function run() {
    let mask = 4294967295n;
    let words = [1779033703n, 3144134277n, 1013904242n, 2773480762n];
    let checksum = 0n;
    let block = 0n;

    while (block < 256n) {
        let a = words[0];
        let round = 0n;

        while (round < 64n) {
            let slot = round & 3n;
            let parity = round & 1n;
            let word;
            if (parity === 0n) {
                let current = words[Number(slot)];
                let added = current + a;
                word = added & mask;
            } else {
                let nextSlot = slot + 1n;
                let nextIndex = nextSlot & 3n;
                let current = words[Number(nextIndex)];
                let xored = current ^ a;
                word = xored & mask;
            }

            let right = word >> 2n;
            let left = word << 30n;
            let combined = right | left;
            let mixed = combined ^ a;
            let sum1 = mixed + word;
            let sum2 = sum1 + block;
            let sum3 = sum2 + round;
            a = sum3 & mask;
            words[Number(slot)] = a;
            round = round + 1n;
        }

        let checksumSum = checksum + a;
        checksum = checksumSum & mask;
        block = block + 1n;
    }

    return Number(checksum);
}

globalThis.truffleRun = run;
