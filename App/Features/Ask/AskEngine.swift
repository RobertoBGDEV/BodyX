import Foundation
import BodyXCore
#if canImport(FoundationModels)
import FoundationModels
#endif

/// Answers questions from the BodyX library. When Apple Intelligence's on-device model is available
/// it writes the answer from retrieved context only; otherwise a template answer is built from the
/// same retrieval, so every reply is grounded in the evidence-graded content.
struct AskAnswer: Identifiable, Hashable {
    let id = UUID()
    let text: String
    let exercises: [Exercise]
    let targets: [TrainingTarget]
    let studies: [Study]
    let usedOnDeviceModel: Bool
}

@MainActor
final class AskEngine {
    private let library: ContentLibrary
    private let index: SearchIndex
    private let catalog: AnatomyCatalog?

    init(library: ContentLibrary, index: SearchIndex, catalog: AnatomyCatalog?) {
        self.library = library
        self.index = index
        self.catalog = catalog
    }

    static var onDeviceModelAvailable: Bool {
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *) {
            if case .available = SystemLanguageModel.default.availability { return true }
        }
        #endif
        return false
    }

    func answer(_ question: String) async -> AskAnswer {
        let hits = index.search(question, limit: 20)
        var exercises = hits.filter { $0.kind == .exercise }.compactMap { library.exercisesById[$0.key] }
        var targets = hits.filter { $0.kind == .target }.compactMap { library.targetsById[$0.key] }
        let groups = hits.filter { $0.kind == .group }.map(\.key)
        if targets.isEmpty, let g = groups.first { targets = library.targets(inGroup: g) }
        if exercises.count < 2 {
            let ids = Set(targets.map(\.id))
            exercises += library.exercises(forTargets: ids).map(\.exercise).filter { e in !exercises.contains(e) }
        }
        exercises = Array(exercises.prefix(4))
        targets = Array(targets.prefix(3))
        let studies = exercises.compactMap { library.lab(for: $0) }.flatMap(\.evidence.studies).compactMap { library.studiesById[$0] }
        let uniqueStudies = Array(Set(studies)).sorted { $0.year > $1.year }

        if let modelText = await modelAnswer(question: question, exercises: exercises, targets: targets, studies: uniqueStudies) {
            return AskAnswer(text: modelText, exercises: exercises, targets: targets, studies: uniqueStudies, usedOnDeviceModel: true)
        }
        return AskAnswer(text: templateAnswer(question: question, exercises: exercises, targets: targets),
                         exercises: exercises, targets: targets, studies: uniqueStudies, usedOnDeviceModel: false)
    }

    private func context(exercises: [Exercise], targets: [TrainingTarget], studies: [Study]) -> String {
        var lines: [String] = []
        for t in targets {
            lines.append("MUSCLE \(t.name) (\(t.anatomical))\(t.note.map { ": " + $0 } ?? "")")
        }
        for e in exercises {
            let muscles = e.muscles.map { "\(library.targetsById[$0.target]?.name ?? $0.target) [\($0.role.label)]" }.joined(separator: ", ")
            lines.append("EXERCISE \(e.name): \(e.summary) Muscles: \(muscles). Cues: \(e.cues.joined(separator: "; ")).")
        }
        for s in studies {
            lines.append("STUDY \(s.authors) \(s.year): \(s.finding)")
        }
        return lines.joined(separator: "\n")
    }

    private func modelAnswer(question: String, exercises: [Exercise], targets: [TrainingTarget], studies: [Study]) async -> String? {
        #if canImport(FoundationModels)
        if #available(iOS 26.0, *) {
            guard case .available = SystemLanguageModel.default.availability else { return nil }
            let session = LanguageModelSession(instructions: """
            You are BodyX, a concise strength-training anatomy coach. Answer in 3 to 5 sentences using ONLY \
            the facts in the CONTEXT. Name specific exercises and muscles from the context. If the question \
            involves pain or injury, advise seeing a physiotherapist and do not diagnose. If the context does \
            not answer the question, say so briefly.
            """)
            let prompt = "CONTEXT:\n\(context(exercises: exercises, targets: targets, studies: studies))\n\nQUESTION: \(question)"
            do {
                let response = try await session.respond(to: prompt)
                let text = response.content.trimmingCharacters(in: .whitespacesAndNewlines)
                return text.isEmpty ? nil : text
            } catch {
                return nil
            }
        }
        #endif
        return nil
    }

    private func templateAnswer(question: String, exercises: [Exercise], targets: [TrainingTarget]) -> String {
        let q = question.lowercased()
        var parts: [String] = []
        if let t = targets.first {
            parts.append("\(t.name) is the \(t.anatomical.lowercased()).")
            if let note = t.note { parts.append(note) }
        }
        if !exercises.isEmpty {
            let names = exercises.prefix(3).map(\.name)
            parts.append("Best matches in the library: \(names.joined(separator: ", ")).")
            if let first = exercises.first { parts.append(first.summary) }
        }
        if q.contains("pain") || q.contains("hurt") || q.contains("injur") || q.contains("bugs my") {
            parts.append("If something hurts, reduce the load or range and see a physiotherapist if it persists. BodyX doesn't diagnose.")
        }
        if parts.isEmpty {
            parts.append("I couldn't find that in the library yet. Try naming a muscle or an exercise, for example \"upper chest\" or \"RDL\".")
        }
        return parts.joined(separator: " ")
    }
}
