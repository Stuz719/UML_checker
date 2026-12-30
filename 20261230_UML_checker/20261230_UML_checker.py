"""Tkinter application for checking common issues in UML XML/XMI exports."""

from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import xml.etree.ElementTree as ET


CLASS_TYPES = {"class", "interface", "enumeration", "datatype", "primitivetype"}
RELATIONSHIP_TYPES = {
	"association", "generalization", "realization", "dependency", "abstraction",
	"usage", "communicationpath", "connector", "include", "extend",
}
ENDPOINT_KEYS = {
	"source", "target", "client", "supplier", "start", "end", "parent",
	"child", "general", "specific", "memberend", "participant", "type",
}


def xml_name(name: str) -> str:
	"""Normalize a namespaced XML element or attribute name."""
	return name.rsplit("}", 1)[-1].split(":")[-1].lower()


def references(value: str) -> list[str]:
	"""Split whitespace/comma-separated XML references and remove URI fragments."""
	return [part.rsplit("#", 1)[-1] for part in re.split(r"[\s,]+", value.strip()) if part]


def validate_file(path: Path) -> list[str]:
	"""Return basic structural findings for a UML XML/XMI document."""
	try:
		root = ET.parse(path).getroot()
	except (ET.ParseError, OSError) as exc:
		return [f"Unable to parse file: {exc}"]

	nodes = list(root.iter())
	class_ids: dict[str, str] = {}
	all_ids: set[str] = set()
	for node in nodes:
		attrs = {xml_name(key): value for key, value in node.attrib.items()}
		element_id = attrs.get("id") or attrs.get("xmi:id")
		if element_id:
			all_ids.add(element_id)
		kind = xml_name(node.tag)
		if kind in CLASS_TYPES:
			name = attrs.get("name", "(unnamed)")
			if element_id:
				class_ids[element_id] = name

	if not class_ids:
		return ["No class-like UML elements with IDs were found. Verify this is a UML XML/XMI export."]

	connected: set[str] = set()
	findings: list[str] = []
	relationship_count = 0
	unresolved: set[tuple[str, str]] = set()

	for node in nodes:
		kind = xml_name(node.tag)
		attrs = {xml_name(key): value for key, value in node.attrib.items()}
		is_relationship = kind in RELATIONSHIP_TYPES or any(
			key in attrs for key in ("source", "target", "client", "supplier")
		)
		if not is_relationship:
			continue
		relationship_count += 1
		refs: list[str] = []
		for key in ENDPOINT_KEYS:
			if attrs.get(key):
				refs.extend(references(attrs[key]))
		# UML XMI often represents ends/generalizations as nested elements.
		for child in node.iter():
			if child is node:
				continue
			child_attrs = {xml_name(key): value for key, value in child.attrib.items()}
			child_kind = xml_name(child.tag)
			for key in ENDPOINT_KEYS | {"href", "idref"}:
				if child_attrs.get(key):
					refs.extend(references(child_attrs[key]))
			if child_kind in {"ownedend", "memberend", "generalization"}:
				if child.text and child.text.strip():
					refs.extend(references(child.text))

		for ref in set(refs):
			if ref in class_ids:
				connected.add(ref)
			elif ref not in all_ids:
				unresolved.add((kind, ref))

	for kind, ref in sorted(unresolved):
		findings.append(f"Unresolved reference '{ref}' in {kind}.")
	for element_id, name in class_ids.items():
		if element_id not in connected:
			findings.append(f"Orphan class '{name}' (ID: {element_id}) has no detected relationship.")

	summary = f"Checked {len(class_ids)} class-like elements and {relationship_count} relationships."
	if not relationship_count:
		findings.insert(0, "No relationships were detected.")
	if not findings:
		findings.append("No common syntax issues detected.")
	return [summary, *findings]


class UMLChecker(tk.Tk):
	def __init__(self) -> None:
		super().__init__()
		self.title("UML Diagram Checker")
		self.geometry("760x500")
		self.minsize(540, 340)
		self.selected_file = tk.StringVar()

		frame = ttk.Frame(self, padding=14)
		frame.pack(fill="both", expand=True)
		ttk.Label(frame, text="UML Diagram Checker", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
		ttk.Label(
			frame,
			text="Open a UML diagram exported as XML/XMI (for example, from Gaphor or Umbrello). Checks cover orphan classes and unresolved relationship references.",
			wraplength=700,
		).pack(anchor="w", pady=(5, 12))

		controls = ttk.Frame(frame)
		controls.pack(fill="x", pady=(0, 10))
		ttk.Entry(controls, textvariable=self.selected_file, state="readonly").pack(side="left", fill="x", expand=True)
		ttk.Button(controls, text="Browse…", command=self.choose_file).pack(side="left", padx=(8, 0))
		ttk.Button(controls, text="Validate", command=self.validate).pack(side="left", padx=(8, 0))

		ttk.Label(frame, text="Results").pack(anchor="w")
		result_frame = ttk.Frame(frame)
		result_frame.pack(fill="both", expand=True, pady=(4, 0))
		self.output = tk.Text(result_frame, wrap="word", state="disabled")
		scrollbar = ttk.Scrollbar(result_frame, orient="vertical", command=self.output.yview)
		self.output.configure(yscrollcommand=scrollbar.set)
		self.output.pack(side="left", fill="both", expand=True)
		scrollbar.pack(side="right", fill="y")
		self.show_results(["Select a UML XML/XMI file to begin."])

	def choose_file(self) -> None:
		filename = filedialog.askopenfilename(
			title="Select UML diagram",
			filetypes=[("UML/XML files", "*.xml *.xmi *.uml"), ("All files", "*.*")],
		)
		if filename:
			self.selected_file.set(filename)
			self.validate()

	def validate(self) -> None:
		filename = self.selected_file.get()
		if not filename:
			messagebox.showinfo("No file selected", "Choose a UML XML/XMI file first.")
			return
		self.show_results(validate_file(Path(filename)))

	def show_results(self, lines: list[str]) -> None:
		self.output.configure(state="normal")
		self.output.delete("1.0", "end")
		self.output.insert("end", "\n".join(f"• {line}" for line in lines))
		self.output.configure(state="disabled")


if __name__ == "__main__":
	UMLChecker().mainloop()
