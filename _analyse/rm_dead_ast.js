const ts = require('typescript');
const fs = require('fs');

const path = 'D:/PROJETS/evo-log-pro/evo-log-frontend/src/lib/api-client.ts';
const src = fs.readFileSync(path, 'utf8');

const dead = new Set(['createAgency','updateAgency','deleteAgency','getCompany','listCompanyAdmins','createCompanyAdmin','createMember','updateMember','setMemberRoles','toggleMemberStatus','updatePlanning','listRolesWithPermissions','checkPermission','myAccreditations','updateAccreditation','deleteSharedAccess','createMission','demarrerMission','createCamion','getGPS','getPannes','updatePanne','debloquerCamion','associerRemorque','dissocierRemorque','getHistoriqueCouplage','getPayroll','createChartAccount','createRequisition','getRequisition','updateRequisition','deleteRequisition','submitRequisition','approveRequisition','rejectRequisition','getStock','getWorkshopRepairs','createZone','updateZone','deleteZone','createEmplacement','updateEmplacement','deleteEmplacement','createWorkshopRepair','getClient','getSupplier','createSupplier','updateSupplier','getArticle','getTier','getIncoterms','getContainerTypes','createNomenclature','getTauxBEAC','getCorridors','generateStockValuationReport','generateMouvementAnalysisReport','generateClientPerformanceReport','exportReportToCSV','exportReportToJSON','deleteMagasin','createClient','updateClient','deleteClient','getReceptions','createReceptionMag3','getDeclarationReceptionsSummary','getDeclarationReceptionsHistory','getCommandes','getTransactions','updateBande','generateWavePicking','regulariserInventaire','postDemandForecast','postStockTurnoverAnalysis','postSafetyStockCalculation','postAnomalyDetection','getForumMessages','postForumMessage','getWebRTCConfig','fetchPendingSignals','getCallStatus','getPasserellesEnAttente','getPasserelles','importBaplie','exportBaplie','assignYardSlot','calculatePortDues','generatePortInvoice','destockerPieces','getCarnetEntretien','diagnostiquerTelematics','deleteQhseRecord','createPermisTravail','checkIMDGSegregation','getBilanCSSTCNPS','getSchema','getProjet','getProgrammation','getMarche','getTitre','getConcession','getInfrastructure','getDragage','getAutorisation','getCotations','createCotation','createEpod','createAudit','updateAudit','getTicket','getNotificationPreferences','updateNotificationPreferences','getVehicle','updateVehicle','deleteVehicle','getFuelRecords','createFuelRecord','getCustomer','updateCustomer','deleteCustomer','getContracts','getAdminLogs','exportLogs','getTemplates','createTemplate','markRead','submitCotation','createWorkOrder','createBureau','getPaieProgressifs','getPaieBulletinPdfUrl','getFraisRapports']);

const sf = ts.createSourceFile(path, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
const ranges = [];
const found = new Set();

function visit(node) {
  if (ts.isPropertyAssignment(node) || ts.isMethodDeclaration(node) || ts.isPropertyDeclaration(node)) {
    const name = node.name && (ts.isIdentifier(node.name) || ts.isStringLiteral(node.name)) ? node.name.text : null;
    if (name && dead.has(name)) {
      let start = node.getStart(sf);
      let end = node.getEnd();
      // include trailing comma and the rest of the line (whitespace up to newline)
      while (end < src.length && (src[end] === ' ' || src[end] === '\t')) end++;
      if (src[end] === ',') end++;
      while (end < src.length && (src[end] === ' ' || src[end] === '\t')) end++;
      if (src[end] === '\r') end++;
      if (src[end] === '\n') end++;
      // include leading indentation of the member's first line
      while (start > 0 && (src[start - 1] === ' ' || src[start - 1] === '\t')) start--;
      ranges.push([start, end]);
      found.add(name);
    }
  }
  ts.forEachChild(node, visit);
}
visit(sf);

const missing = [...dead].filter(d => !found.has(d));
if (missing.length) console.log('NOT FOUND:', missing.join(','));

ranges.sort((a, b) => b[0] - a[0]);
let out = src;
for (const [s, e] of ranges) out = out.slice(0, s) + out.slice(e);
fs.writeFileSync(path, out);
console.log('removed:', ranges.length, 'members');
